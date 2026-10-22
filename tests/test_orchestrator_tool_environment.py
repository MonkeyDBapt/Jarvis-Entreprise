from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.core import Agent, SecurityController
from jarvis.integrations import build_tool_environment
from jarvis.orchestrator import JarvisOrchestrator


class ToolEnvironmentOrchestratorTests(unittest.TestCase):
    def test_tools_are_registered_without_automatic_assignment_or_permission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(
                filesystem_root=Path(directory) / "sandbox",
                web_allowed_hosts={"example.com"},
                github_allowed_repositories={"example/repository"},
            )
            orchestrator = JarvisOrchestrator(tool_environment=environment)
            orchestrator.register_agent(Agent(id="agent-1", name="Agent"))
            orchestrator.lifecycle.activate("agent-1")

            self.assertTrue(orchestrator.capability_registry.contains("system_info"))
            self.assertFalse(
                orchestrator.can_execute_capability("agent-1", "agent-1", "system_info")
            )

    def test_tool_execution_uses_shared_explicit_permission_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "sandbox"
            environment = build_tool_environment(
                filesystem_root=root,
                web_allowed_hosts={"example.com"},
                github_allowed_repositories={"example/repository"},
            )
            (root / "note.txt").write_text("approved content", encoding="utf-8")
            orchestrator = JarvisOrchestrator(tool_environment=environment)
            orchestrator.register_agent(Agent(id="agent-1", name="Agent"))
            orchestrator.lifecycle.activate("agent-1")

            orchestrator.capability_assignment.assign("agent-1", "file_read")
            environment.security.allow("agent-1", "read", "tool:file_read")

            result = orchestrator.execute_capability(
                subject_id="agent-1",
                agent_id="agent-1",
                capability_id="file_read",
                payload={"path": "note.txt", "subject_id": "untrusted-payload"},
            )

            self.assertEqual(result, {"content": "approved content"})

    def test_tool_environment_must_share_the_orchestrator_security_controller(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(
                filesystem_root=Path(directory) / "sandbox",
                web_allowed_hosts={"example.com"},
                github_allowed_repositories={"example/repository"},
            )
            with self.assertRaisesRegex(ValueError, "doivent partager le même contrôleur"):
                JarvisOrchestrator(
                    security_controller=SecurityController(),
                    tool_environment=environment,
                )


if __name__ == "__main__":
    unittest.main()
