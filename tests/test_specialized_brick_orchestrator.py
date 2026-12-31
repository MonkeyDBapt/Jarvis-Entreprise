from __future__ import annotations

import tempfile
import unittest

from jarvis.core import (
    AutonomyLevel,
    AutonomyPolicy,
    Permission,
    PermissionAssignment,
    PermissionAssignmentRegistry,
    SpecializedBrick,
    SpecializedBrickRegistry,
    SpecializedBrickIntegration,
    SpecializedBrickControl,
    SecurityController,
    ApprovalRequiredError,
    SecurityStore,
)
from jarvis.orchestrator.specialized_brick_orchestrator import SpecializedBrickOrchestrator
from jarvis.observability import AuditEventType, AuditRecorder


class FakeBrickAdapter:
    @property
    def brick_id(self) -> str:
        return "brick.demo"

    def supports(self, capability_id: str) -> bool:
        return capability_id == "demo.execute"

    def execute(self, capability_id: str, payload=None):
        return {"capability": capability_id, "payload": payload}


class SpecializedBrickOrchestratorTests(unittest.TestCase):
    def setUp(self) -> None:
        permissions = PermissionAssignmentRegistry()
        permissions.register(
            PermissionAssignment(
                Permission(
                    "agent-1",
                    "execute",
                    "brick:brick.demo:capability:demo.execute",
                ),
                "brick:brick.demo",
            )
        )
        self.orchestrator = SpecializedBrickOrchestrator(
            permission_registry=permissions
        )
        self.orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        self.orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())

    def test_brick_is_registered_and_executable_through_orchestrator(self) -> None:
        self.assertTrue(
            self.orchestrator.can_execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
                AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
            )
        )
        result = self.orchestrator.execute_specialized_brick(
            "agent-1",
            "brick.demo",
            "demo.execute",
            {"value": 1},
            AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
        )
        self.assertEqual(
            result,
            {"capability": "demo.execute", "payload": {"value": 1}},
        )

    def test_permission_control_is_enforced_at_orchestrator_boundary(self) -> None:
        with self.assertRaises(PermissionError):
            self.orchestrator.execute_specialized_brick(
                "agent-2",
                "brick.demo",
                "demo.execute",
                autonomy_policy=AutonomyPolicy("agent-2", AutonomyLevel.BOUNDED),
            )

    def test_human_control_is_not_bypassed(self) -> None:
        with self.assertRaises(PermissionError):
            self.orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
            )

    def test_shared_security_controller_is_the_default_brick_authority(self) -> None:
        security = SecurityController()
        orchestrator = SpecializedBrickOrchestrator(security_controller=security)
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )
        with self.assertRaises(PermissionError):
            orchestrator.execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", autonomy_policy=policy
            )

        security.allow(
            "agent-1",
            "execute",
            "brick:brick.demo:capability:demo.execute",
            scope="brick:brick.demo",
        )
        self.assertTrue(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )
        self.assertEqual(
            orchestrator.execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", {"value": 2}, policy
            ),
            {"capability": "demo.execute", "payload": {"value": 2}},
        )

        security.revoke(
            "agent-1",
            "execute",
            "brick:brick.demo:capability:demo.execute",
            scope="brick:brick.demo",
        )
        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )

    def test_explicit_empty_legacy_registry_overrides_shared_controller(self) -> None:
        security = SecurityController()
        security.allow(
            "agent-1",
            "execute",
            "brick:brick.demo:capability:demo.execute",
            scope="brick:brick.demo",
        )
        legacy_permissions = PermissionAssignmentRegistry()
        orchestrator = SpecializedBrickOrchestrator(
            security_controller=security,
            permission_registry=legacy_permissions,
        )
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

        # An explicitly supplied empty legacy registry remains deny-by-default;
        # it must not be treated as absent and replaced by shared grants.
        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )
        with self.assertRaises(PermissionError):
            orchestrator.execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", autonomy_policy=policy
            )

    def test_can_execute_is_false_when_adapter_is_missing(self) -> None:
        security = SecurityController()
        security.allow(
            "agent-1",
            "execute",
            "brick:brick.demo:capability:demo.execute",
            scope="brick:brick.demo",
        )
        orchestrator = SpecializedBrickOrchestrator(security_controller=security)
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )
        with self.assertRaisesRegex(LookupError, "adaptateur"):
            orchestrator.execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", autonomy_policy=policy
            )

    def test_can_execute_rejects_undeclared_brick_capability(self) -> None:
        orchestrator = SpecializedBrickOrchestrator(
            permission_registry=PermissionAssignmentRegistry()
        )
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())

        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.unknown",
                AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
            )
        )
        with self.assertRaisesRegex(ValueError, "n'est pas déclarée"):
            orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.unknown",
                autonomy_policy=AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
            )

    def test_shared_security_controller_audits_final_brick_authorization(self) -> None:
        audit = AuditRecorder()
        security = SecurityController(audit_recorder=audit)
        security.allow(
            "agent-1",
            "execute",
            "brick:brick.demo:capability:demo.execute",
            scope="brick:brick.demo",
        )
        audit.clear()
        orchestrator = SpecializedBrickOrchestrator(security_controller=security)
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())

        orchestrator.execute_specialized_brick(
            "agent-1",
            "brick.demo",
            "demo.execute",
            {"value": "audited"},
            AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
        )

        events = audit.events(event_type=AuditEventType.AUTHORIZED)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].action, "permission.check")
        self.assertEqual(events[0].metadata["resource"], "brick:brick.demo:capability:demo.execute")

    def test_brick_execution_consumes_one_time_agent_permission_only_at_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            token = "test-owner-token"
            store = SecurityStore(f"{directory}/security.sqlite3")
            security = SecurityController(store=store, approval_token=token)
            security.allow(
                "agent-1",
                "execute",
                "brick:brick.demo:capability:demo.execute",
                subject_type="agent",
                scope="brick:brick.demo",
                remaining_uses=1,
                owner_token=token,
            )
            orchestrator = SpecializedBrickOrchestrator(security_controller=security)
            orchestrator.register_specialized_brick(
                SpecializedBrick(
                    id="brick.demo",
                    name="Demo Brick",
                    family="demo",
                    capabilities=["demo.execute"],
                )
            )
            orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
            policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

            self.assertTrue(
                orchestrator.can_execute_specialized_brick(
                    "agent-1", "brick.demo", "demo.execute",
                    policy, subject_type="agent",
                )
            )
            # Availability checks must not consume a single-use permission.
            self.assertTrue(
                security.is_allowed(
                    "agent-1",
                    "execute",
                    "brick:brick.demo:capability:demo.execute",
                    subject_type="agent",
                    scope="brick:brick.demo",
                )
            )

            result = orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
                {"value": "one-time"},
                policy,
                subject_type="agent",
            )
            self.assertEqual(
                result,
                {"capability": "demo.execute", "payload": {"value": "one-time"}},
            )
            self.assertFalse(
                security.is_allowed(
                    "agent-1",
                    "execute",
                    "brick:brick.demo:capability:demo.execute",
                    subject_type="agent",
                    scope="brick:brick.demo",
                )
            )
            with self.assertRaises(PermissionError):
                orchestrator.execute_specialized_brick(
                    "agent-1",
                    "brick.demo",
                    "demo.execute",
                    {"value": "must-not-run"},
                    policy,
                    subject_type="agent",
                )

    def test_persistent_brick_permission_uses_owner_approval_then_single_use_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            token = "test-owner-token"
            store = SecurityStore(f"{directory}/security.sqlite3")
            security = SecurityController(store=store, approval_token=token)
            orchestrator = SpecializedBrickOrchestrator(security_controller=security)
            orchestrator.register_specialized_brick(
                SpecializedBrick(
                    id="brick.demo",
                    name="Demo Brick",
                    family="demo",
                    capabilities=["demo.execute"],
                )
            )
            orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
            policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

            with self.assertRaises(ApprovalRequiredError) as raised:
                orchestrator.execute_specialized_brick(
                    "agent-1",
                    "brick.demo",
                    "demo.execute",
                    {"value": "approved-once"},
                    policy,
                    subject_type="agent",
                )
            pending = security.list_approval_requests(status="pending")
            self.assertEqual(pending[0]["request_id"], raised.exception.request_id)
            self.assertEqual(pending[0]["kind"], "permission")

            security.decide_approval(
                raised.exception.request_id,
                approval_token=token,
                approve=True,
                grant_mode="once",
            )
            result = orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
                {"value": "approved-once"},
                policy,
                subject_type="agent",
            )
            self.assertEqual(
                result,
                {"capability": "demo.execute", "payload": {"value": "approved-once"}},
            )
            self.assertFalse(
                security.is_allowed(
                    "agent-1",
                    "execute",
                    "brick:brick.demo:capability:demo.execute",
                    subject_type="agent",
                    scope="brick:brick.demo",
                )
            )

    def test_persistent_supervised_brick_uses_action_approval(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            token = "test-owner-token"
            store = SecurityStore(f"{directory}/security.sqlite3")
            security = SecurityController(store=store, approval_token=token)
            security.allow(
                "agent-1",
                "execute",
                "brick:brick.demo:capability:demo.execute",
                subject_type="agent",
                scope="brick:brick.demo",
                owner_token=token,
            )
            orchestrator = SpecializedBrickOrchestrator(security_controller=security)
            orchestrator.register_specialized_brick(
                SpecializedBrick(
                    id="brick.demo",
                    name="Demo Brick",
                    family="demo",
                    capabilities=["demo.execute"],
                )
            )
            orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
            policy = AutonomyPolicy("agent-1", AutonomyLevel.SUPERVISED)

            with self.assertRaises(ApprovalRequiredError) as raised:
                orchestrator.execute_specialized_brick(
                    "agent-1",
                    "brick.demo",
                    "demo.execute",
                    {"value": "supervised"},
                    policy,
                    subject_type="agent",
                )
            pending = security.list_approval_requests(status="pending")
            self.assertEqual(pending[0]["request_id"], raised.exception.request_id)
            self.assertEqual(pending[0]["kind"], "action")

            security.decide_approval(
                raised.exception.request_id,
                approval_token=token,
                approve=True,
                grant_mode="once",
            )
            result = orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
                {"value": "supervised"},
                policy,
                subject_type="agent",
            )
            self.assertEqual(
                result,
                {"capability": "demo.execute", "payload": {"value": "supervised"}},
            )
            with self.assertRaises(ApprovalRequiredError):
                orchestrator.execute_specialized_brick(
                    "agent-1",
                    "brick.demo",
                    "demo.execute",
                    {"value": "must-wait-again"},
                    policy,
                    subject_type="agent",
                )

    def test_explicit_empty_brick_registry_is_preserved(self) -> None:
        registry = SpecializedBrickRegistry()
        orchestrator = SpecializedBrickOrchestrator(brick_registry=registry)
        brick = SpecializedBrick(
            id="brick.demo",
            name="Demo Brick",
            family="demo",
            capabilities=["demo.execute"],
        )

        orchestrator.register_specialized_brick(brick)

        self.assertIs(orchestrator.brick_registry, registry)
        self.assertTrue(registry.contains("brick.demo"))

    def test_injected_brick_integration_supplies_its_registry(self) -> None:
        registry = SpecializedBrickRegistry()
        integration = SpecializedBrickIntegration(registry)
        orchestrator = SpecializedBrickOrchestrator(brick_integration=integration)

        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())

        self.assertIs(orchestrator.brick_registry, registry)
        self.assertIs(orchestrator.brick_integration, integration)
        self.assertTrue(integration.has_adapter("brick.demo"))

    def test_mismatched_brick_registry_and_integration_are_rejected(self) -> None:
        registry = SpecializedBrickRegistry()
        integration = SpecializedBrickIntegration(SpecializedBrickRegistry())

        with self.assertRaisesRegex(ValueError, "même instance"):
            SpecializedBrickOrchestrator(
                brick_registry=registry,
                brick_integration=integration,
            )

    def test_mismatched_brick_control_integration_is_rejected(self) -> None:
        registry = SpecializedBrickRegistry()
        integration = SpecializedBrickIntegration(registry)
        control = SpecializedBrickControl(
            integration, PermissionAssignmentRegistry()
        )

        with self.assertRaisesRegex(ValueError, "même instance"):
            SpecializedBrickOrchestrator(brick_control=control)

    def test_default_shared_security_controller_fails_closed(self) -> None:
        orchestrator = SpecializedBrickOrchestrator()
        orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())
        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)

        self.assertFalse(
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", policy
            )
        )
        with self.assertRaises(PermissionError):
            orchestrator.execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute", autonomy_policy=policy
            )


if __name__ == "__main__":
    unittest.main()
