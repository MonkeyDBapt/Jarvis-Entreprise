from __future__ import annotations

import os
import sqlite3
import stat
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch
from pathlib import Path

from jarvis.core import (
    Agent,
    AgentRegistry,
    ApprovalRequiredError,
    Capability,
    CapabilityAssignmentManager,
    CapabilityRegistry,
    AutonomyLevel,
    AutonomyPolicy,
    SecurityController,
    SecurityControlledExecutor,
    SecurityStore,
    Tool,
    ToolRegistry,
)
from jarvis.observability import AuditEvent, AuditEventType, SQLiteAuditRecorder
from jarvis.tools.integration import ToolIntegration
from jarvis.capabilities import BUILTIN_CAPABILITIES
from jarvis.agents import create_first_operational_agent
from jarvis.runtime import RuntimeServiceContainer
from jarvis.interfaces.permissions_cli import main as permissions_cli_main
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class _Adapter:
    tool_id = "tool.read"

    def execute(self, payload=None):
        return {"received": payload}


class PersistentSecurityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "permissions.sqlite3"
        self.audit_database = Path(self.directory.name) / "audit.sqlite3"
        self.token = "test-owner-approval-token"
        self.audit = SQLiteAuditRecorder(self.audit_database)
        self.store = SecurityStore(self.database)
        self.security = SecurityController(
            store=self.store,
            audit_recorder=self.audit,
            approval_token=self.token,
        )

    def grant(self, *args, **kwargs):
        kwargs["owner_token"] = self.token
        return self.security.allow(*args, **kwargs)

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions are not available")
    def test_security_and_audit_databases_and_wal_sidecars_are_private(self):
        for database, store in (
            (self.database, self.store),
            (self.audit_database, self.audit),
        ):
            connection = sqlite3.connect(database)
            try:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute("CREATE TABLE IF NOT EXISTS privacy_probe (value TEXT)")
                connection.execute("INSERT INTO privacy_probe VALUES ('sensitive')")
                connection.commit()
                if store is self.store:
                    store.grant(
                        subject_type="principal",
                        subject_id="privacy-test",
                        action="read",
                        resource="tool:privacy-test",
                        scope="global",
                        created_by="test",
                    )
                else:
                    store.record(AuditEvent.new(
                        AuditEventType.REQUESTED,
                        "privacy_probe",
                        "test",
                    ))
                for path in (
                    database,
                    Path(str(database) + "-wal"),
                    Path(str(database) + "-shm"),
                ):
                    self.assertTrue(path.exists(), f"Expected SQLite file {path.name}")
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)
            finally:
                connection.close()


    def test_persistent_permission_mutations_require_owner_proof(self):
        with self.assertRaises(PermissionError):
            self.security.allow(
                "agent-unauthorized",
                "execute",
                "capability:admin",
                subject_type="agent",
            )
        with self.assertRaises(PermissionError):
            self.security.revoke(
                "agent-unauthorized",
                "execute",
                "capability:admin",
                subject_type="agent",
            )
        self.assertFalse(hasattr(self.security, "store"))
        self.assertFalse(
            self.security.is_allowed(
                "agent-unauthorized", "execute", "capability:admin",
                subject_type="agent",
            )
        )

    def test_grants_survive_controller_and_store_recreation(self):
        self.grant(
            "finance-team",
            "execute",
            "tool:github_read",
            subject_type="team",
            scope="project:finance",
        )

        reopened = SecurityController(store=SecurityStore(self.database))
        self.assertTrue(
            reopened.is_allowed(
                "finance-team",
                "execute",
                "tool:github_read",
                subject_type="team",
                scope="project:finance",
            )
        )
        self.assertFalse(
            reopened.is_allowed(
                "finance-team",
                "execute",
                "tool:github_read",
                subject_type="principal",
                scope="project:finance",
            )
        )
        self.assertFalse(
            reopened.is_allowed(
                "finance-team",
                "execute",
                "tool:github_read",
                subject_type="team",
                scope="global",
            )
        )

    def test_expired_and_revoked_grants_are_denied(self):
        self.grant(
            "agent-1",
            "execute",
            "capability:search",
            subject_type="agent",
            expires_at="2000-01-01T00:00:00+00:00",
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )

        self.grant(
            "agent-1", "execute", "capability:search", subject_type="agent"
        )
        self.assertTrue(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )
        self.security.revoke(
            "agent-1", "execute", "capability:search",
            subject_type="agent",
            owner_token=self.token,
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )
        self.assertTrue(
            any(item["revoked_at"] for item in self.store.list_grants(include_revoked=True))
        )

    def test_one_time_grant_is_consumed_only_at_final_boundary(self):
        self.grant(
            "agent-1",
            "execute",
            "capability:once",
            subject_type="agent",
            remaining_uses=1,
        )
        self.security.authorize(
            "agent-1", "execute", "capability:once",
            subject_type="agent", consume=False,
        )
        self.assertTrue(
            self.security.is_allowed(
                "agent-1", "execute", "capability:once", subject_type="agent"
            )
        )
        self.security.authorize(
            "agent-1", "execute", "capability:once", subject_type="agent"
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1", "execute", "capability:once", subject_type="agent"
            )
        )
        with self.assertRaises(PermissionError):
            self.security.authorize(
                "agent-1", "execute", "capability:once", subject_type="agent"
            )


    def test_one_time_grant_is_consumed_atomically_across_controllers(self):
        self.grant(
            "agent-race",
            "execute",
            "capability:race",
            subject_type="agent",
            remaining_uses=1,
        )
        controllers = [
            SecurityController(store=SecurityStore(self.database))
            for _ in range(8)
        ]

        def attempt(controller):
            try:
                controller.authorize(
                    "agent-race",
                    "execute",
                    "capability:race",
                    subject_type="agent",
                )
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(attempt, controllers))
        self.assertEqual(sum(outcomes), 1)

    def test_permission_approval_is_pending_until_owner_approves(self):
        request = self.security.request_approval(
            "agent-1",
            "execute",
            "capability:search",
            subject_type="agent",
            requested_by="agent-1",
            reason="Test request",
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )
        with self.assertRaises(PermissionError):
            self.security.decide_approval(
                request["request_id"],
                approval_token="wrong-token",
                approve=True,
            )

        approved = self.security.decide_approval(
            request["request_id"],
            approval_token=self.token,
            approve=True,
            grant_mode="once",
        )
        self.assertEqual(approved["status"], "approved")
        self.assertTrue(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )
        self.security.authorize(
            "agent-1", "execute", "capability:search", subject_type="agent"
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1", "execute", "capability:search", subject_type="agent"
            )
        )


    def test_temporary_and_permanent_approval_modes(self):
        temporary = self.security.request_approval(
            "agent-temp", "execute", "capability:temporary", subject_type="agent"
        )
        self.security.decide_approval(
            temporary["request_id"],
            approval_token=self.token,
            approve=True,
            grant_mode="temporary",
            duration_seconds=600,
        )
        temporary_grant = next(
            item for item in self.store.list_grants()
            if item["subject_id"] == "agent-temp"
        )
        self.assertIsNotNone(temporary_grant["expires_at"])
        self.assertIsNone(temporary_grant["remaining_uses"])
        self.assertTrue(
            self.security.is_allowed(
                "agent-temp", "execute", "capability:temporary", subject_type="agent"
            )
        )

        permanent = self.security.request_approval(
            "agent-permanent", "execute", "capability:permanent", subject_type="agent"
        )
        self.security.decide_approval(
            permanent["request_id"],
            approval_token=self.token,
            approve=True,
            grant_mode="permanent",
        )
        permanent_grant = next(
            item for item in self.store.list_grants()
            if item["subject_id"] == "agent-permanent"
        )
        self.assertIsNone(permanent_grant["expires_at"])
        self.assertIsNone(permanent_grant["remaining_uses"])

    def test_supervised_action_approval_does_not_create_permission(self):
        request = self.security.request_approval(
            "agent-1",
            "publish",
            "project:release",
            subject_type="agent",
            scope="project:release",
            kind="action",
            reason="Supervised operation",
        )
        with self.assertRaises(ValueError):
            self.security.decide_approval(
                request["request_id"],
                approval_token=self.token,
                approve=True,
                grant_mode="permanent",
            )
        # The rejected decision must leave the request pending.
        self.assertEqual(
            self.security.list_approval_requests(status="pending")[0]["request_id"],
            request["request_id"],
        )
        self.security.decide_approval(
            request["request_id"],
            approval_token=self.token,
            approve=True,
            grant_mode="once",
        )
        self.assertFalse(
            self.security.is_allowed(
                "agent-1",
                "publish",
                "project:release",
                subject_type="agent",
                scope="project:release",
            )
        )
        self.assertTrue(
            self.security.consume_action_approval(
                "agent-1",
                "publish",
                "project:release",
                subject_type="agent",
                scope="project:release",
            )
        )
        self.assertFalse(
            self.security.consume_action_approval(
                "agent-1",
                "publish",
                "project:release",
                subject_type="agent",
                scope="project:release",
            )
        )


    def test_orchestration_consumes_one_time_permission_and_supervised_approval(self):
        orchestrator = JarvisOrchestrator(security_controller=self.security)
        self.grant(
            "agent-control",
            "execute",
            "capability:control",
            subject_type="agent",
            remaining_uses=1,
        )
        bounded = OrchestrationRequest(
            message="run bounded action",
            subject_id="agent-control",
            subject_type="agent",
            action="execute",
            resource="capability:control",
            authorization_scope="global",
            autonomy_policy=AutonomyPolicy("agent-control", AutonomyLevel.BOUNDED),
        )
        decision = orchestrator._enforce_control(bounded)
        self.assertIsNotNone(decision)
        self.assertFalse(
            self.security.is_allowed(
                "agent-control", "execute", "capability:control",
                subject_type="agent",
            )
        )

        self.grant(
            "agent-supervised",
            "publish",
            "project:release",
            subject_type="agent",
        )
        supervised = OrchestrationRequest(
            message="publish release",
            subject_id="agent-supervised",
            subject_type="agent",
            action="publish",
            resource="project:release",
            authorization_scope="global",
            autonomy_policy=AutonomyPolicy(
                "agent-supervised", AutonomyLevel.SUPERVISED
            ),
        )
        with self.assertRaises(ApprovalRequiredError) as raised:
            orchestrator._enforce_control(supervised)
        pending = next(
            item for item in self.security.list_approval_requests(status="pending")
            if item["request_id"] == raised.exception.request_id
        )
        self.assertEqual(pending["kind"], "action")
        self.security.decide_approval(
            pending["request_id"],
            approval_token=self.token,
            approve=True,
            grant_mode="once",
        )
        orchestrator._enforce_control(supervised)
        with self.assertRaises(ApprovalRequiredError):
            orchestrator._enforce_control(supervised)

    def test_pending_requests_are_deduplicated(self):
        first = self.security.request_approval(
            "agent-1", "execute", "capability:search", subject_type="agent"
        )
        second = self.security.request_approval(
            "agent-1", "execute", "capability:search", subject_type="agent"
        )
        self.assertEqual(first["request_id"], second["request_id"])


    def test_only_internal_response_capability_is_permission_exempt(self):
        response = next(item for item in BUILTIN_CAPABILITIES if item.id == "response")
        self.assertFalse(response.requires_permission)
        self.assertTrue(
            all(item.requires_permission for item in BUILTIN_CAPABILITIES if item.id != "response")
        )
        agents = AgentRegistry()
        agents.register(Agent("jarvis-assistant", "JARVIS"))
        capabilities = CapabilityRegistry()
        capabilities.register(response)
        assignment = CapabilityAssignmentManager(agents, capabilities)
        assignment.assign("jarvis-assistant", "response")
        from jarvis.core.capability_execution import CapabilityExecutor

        executor = CapabilityExecutor(agents, capabilities, assignment)
        executor.register_handler("response", lambda payload: payload)
        controlled = SecurityControlledExecutor(executor, self.security)
        self.assertTrue(controlled.can_execute("jarvis-assistant", "jarvis-assistant", "response"))
        self.assertEqual(
            controlled.execute("jarvis-assistant", "jarvis-assistant", "response", "ready"),
            "ready",
        )
        self.assertFalse(
            self.security.is_allowed(
                "jarvis-assistant", "execute", "capability:response"
            )
        )

    def test_denied_execution_creates_request_and_never_runs_before_approval(self):
        agents = AgentRegistry()
        agents.register(Agent("agent-1", "Agent 1"))
        capabilities = CapabilityRegistry()
        capabilities.register(
            Capability(
                "search",
                "Search",
                permission_action="execute",
                permission_resource="capability:search",
            )
        )
        assignment = CapabilityAssignmentManager(agents, capabilities)
        assignment.assign("agent-1", "search")
        from jarvis.core.capability_execution import CapabilityExecutor

        executor = CapabilityExecutor(agents, capabilities, assignment)
        calls = []
        executor.register_handler("search", lambda value: calls.append(value) or "done")
        controlled = SecurityControlledExecutor(executor, self.security)

        with self.assertRaises(ApprovalRequiredError) as raised:
            controlled.execute("agent-1", "agent-1", "search", {"query": "test"})
        self.assertEqual(calls, [])
        pending = self.security.list_approval_requests(status="pending")
        self.assertEqual(pending[0]["request_id"], raised.exception.request_id)

        self.security.decide_approval(
            raised.exception.request_id,
            approval_token=self.token,
            approve=True,
            grant_mode="once",
        )
        self.assertEqual(
            controlled.execute("agent-1", "agent-1", "search", {"query": "test"}),
            "done",
        )
        self.assertEqual(calls, [{"query": "test"}])
        with self.assertRaises(ApprovalRequiredError):
            controlled.execute("agent-1", "agent-1", "search", {"query": "again"})
        self.assertEqual(calls, [{"query": "test"}])

    def test_tool_boundary_consumes_the_single_use_grant_once(self):
        registry = ToolRegistry()
        registry.register(
            Tool(
                id="tool.read",
                name="Read tool",
                configuration={
                    "permission_action": "read",
                    "permission_resource": "tool:read",
                },
            )
        )
        integration = ToolIntegration(registry, self.security)
        integration.register_adapter(_Adapter())
        self.grant(
            "agent-1",
            "read",
            "tool:read",
            subject_type="agent",
            remaining_uses=1,
        )
        # The outer capability boundary checks without consuming; the tool
        # integration is the final boundary and consumes the one-time grant.
        self.security.authorize(
            "agent-1", "read", "tool:read",
            subject_type="agent", consume=False,
        )
        self.assertEqual(
            integration.execute(
                "agent-1", "tool.read", {"path": "safe.txt"}, subject_type="agent"
            ),
            {"received": {"path": "safe.txt"}},
        )
        with self.assertRaises(PermissionError):
            integration.execute(
                "agent-1", "tool.read", {"path": "safe.txt"}, subject_type="agent"
            )

    def test_audit_is_persistent_and_redacts_secret_metadata(self):
        event = AuditEvent.new(
            AuditEventType.CONFIGURED,
            "test.audit",
            "security",
            reason="request failed: api_token=must-not-persist token=bare-secret",
            metadata={
                "api_token": "must-not-persist",
                "nested": {"password": "also-secret", "safe": "visible"},
            },
        )
        self.audit.record(event)
        reopened = SQLiteAuditRecorder(self.audit_database)
        stored = reopened.events()[0].metadata
        self.assertEqual(stored["api_token"], "[REDACTED]")
        self.assertIn("api_token=[REDACTED]", reopened.events()[0].reason)
        self.assertIn("token=[REDACTED]", reopened.events()[0].reason)
        self.assertEqual(stored["nested"]["password"], "[REDACTED]")
        self.assertEqual(stored["nested"]["safe"], "visible")
        self.assertNotIn("must-not-persist", str(stored))



    def test_operational_agent_preparation_never_grants_permissions(self):
        orchestrator = JarvisOrchestrator(security_controller=self.security)
        agent = create_first_operational_agent(orchestrator)
        agent.prepare()
        for capability in BUILTIN_CAPABILITIES:
            resource = capability.permission_resource or f"capability:{capability.id}"
            self.assertFalse(
                self.security.is_allowed(
                    agent.definition.id,
                    capability.permission_action,
                    resource,
                ),
                f"prepare() must not grant {capability.id}",
            )


    def test_permissions_cli_can_read_audit_without_mutating_rights(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            with patch.dict(
                os.environ,
                {"JARVIS_DATA_DIR": str(Path(runtime_dir) / "data")},
            ):
                self.assertEqual(permissions_cli_main(["audit", "--limit", "10"]), 0)
                self.assertEqual(permissions_cli_main(["audit", "--limit", "0"]), 2)

    def test_runtime_containers_reuse_persistent_security_and_audit(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            environment = {
                "JARVIS_DATA_DIR": str(Path(runtime_dir) / "data"),
                "JARVIS_WORKSPACE": str(Path(runtime_dir) / "workspace"),
            }
            with patch.dict(os.environ, environment):
                first = RuntimeServiceContainer()
                owner_token_path = Path(environment["JARVIS_DATA_DIR"]) / "owner-approval.token"
                owner_token = owner_token_path.read_text(encoding="utf-8").strip()
                first.security_controller.allow(
                    "agent-runtime",
                    "execute",
                    "capability:runtime-test",
                    subject_type="agent",
                    owner_token=owner_token,
                )
                first.close()

                if os.name == "posix":
                    os.chmod(owner_token_path, 0o644)

                second = RuntimeServiceContainer()
                try:
                    self.assertEqual(
                        owner_token_path.read_text(encoding="utf-8").strip(),
                        owner_token,
                    )
                    if os.name == "posix":
                        self.assertEqual(stat.S_IMODE(owner_token_path.stat().st_mode), 0o600)
                    self.assertTrue(
                        second.security_controller.is_allowed(
                            "agent-runtime",
                            "execute",
                            "capability:runtime-test",
                            subject_type="agent",
                        )
                    )
                    first_orchestrator = second.create_orchestrator()
                    second_orchestrator = second.create_orchestrator()
                    self.assertIs(
                        first_orchestrator.security_controller,
                        second_orchestrator.security_controller,
                    )
                    self.assertIs(
                        first_orchestrator.audit_recorder,
                        second_orchestrator.audit_recorder,
                    )
                finally:
                    second.close()


if __name__ == "__main__":
    unittest.main()
