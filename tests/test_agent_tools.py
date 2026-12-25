from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core import save_custom_agent_manifest
from jarvis.interfaces.contracts import InterfaceInput
from jarvis.pipeline import ProcessingPipeline
from jarvis.runtime import RuntimeServiceContainer


def read(path: str) -> str:
    return json.dumps({"jarvis_tool": "file_read", "input": {"path": path}})


class _ScriptedRuntime:
    """Model giving prepared answers and keeping what it was sent."""

    def __init__(self) -> None:
        self.answers: list[str] = []
        self.prompts: list[str] = []

    def chat(self, message: str, **_: object) -> str:
        self.prompts.append(message)
        return self.answers.pop(0)


class AgentToolTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict(os.environ, {
            "JARVIS_DATA_DIR": directory.name, "JARVIS_WORKSPACE": str(Path(directory.name, "workspace")),
        })
        environment.start()
        self.addCleanup(environment.stop)
        save_custom_agent_manifest({"version": 1, "agents": [
            {"id": "custom/lecteur", "name": "Lecteur", "capabilities": ["file_read", "analyse"]},
            {"id": "custom/autre", "name": "Autre", "capabilities": []},
        ]})
        self.services = RuntimeServiceContainer()
        self.addCleanup(self.services.close)
        self.runtime = _ScriptedRuntime()

        def orchestrator():
            created = self.services.create_orchestrator()
            created.hermes_executor.runtime = self.runtime
            return created

        self.pipeline = ProcessingPipeline("api", orchestrator, tool_environment=self.services.tool_environment)
        self.addCleanup(self.pipeline.close)
        Path(directory.name, "workspace", "notes.txt").write_text("Rendez-vous à 14 h", encoding="utf-8")
        Path(directory.name, "secret.txt").write_text("hors zone", encoding="utf-8")

    def _ask(self, *answers: str, agent: str = "custom/lecteur") -> str:
        self.runtime.answers, self.runtime.prompts = list(answers), []
        output = asyncio.run(self.pipeline.process(InterfaceInput(
            interface_id="api", payload={"message": "Que dit la note ?", "agent_id": agent}, session_id=agent,
        )))
        self.assertTrue(output.success, output.error)
        return output.payload["response"]

    def _allow(self) -> None:
        self.services.grant_permission("custom/lecteur", "read", "tool:file_read")

    def test_agent_reads_an_allowed_file(self) -> None:
        self._allow()
        self.assertEqual(self._ask(f"```json\n{read('notes.txt')}\n```", "À 14 h."), "À 14 h.")
        self.assertNotIn("Rendez-vous", self.runtime.prompts[0])
        self.assertIn("Rendez-vous à 14 h", self.runtime.prompts[1])

    def test_agent_cannot_leave_the_workspace(self) -> None:
        self._allow()
        self._ask(read("../secret.txt"), "Je ne peux pas.")
        self.assertIn("hors de la zone autorisée", self.runtime.prompts[1])
        self.assertNotIn("hors zone", self.runtime.prompts[1])

    def test_missing_permission_asks_the_owner_without_reading(self) -> None:
        self.assertIn("écran Sécurité", self._ask(read("notes.txt")))
        self.assertEqual(len(self.runtime.prompts), 1)
        pending = self.services.security_controller.list_approval_requests(status="pending")
        self.assertEqual([(item["subject_id"], item["resource"]) for item in pending], [("custom/lecteur", "tool:file_read")])

    def test_unassigned_tool_is_neither_offered_nor_run(self) -> None:
        self.services.grant_permission("custom/autre", "read", "tool:file_read")
        self.assertEqual(self._ask(read("notes.txt"), agent="custom/autre"), read("notes.txt"))
        self.assertNotIn("jarvis_tools", self.runtime.prompts[0])
        self._allow()
        self._ask(json.dumps({"jarvis_tool": "system_info", "input": {}}), "Non.")
        self.assertIn("n'est pas affecté", self.runtime.prompts[1])

    def test_reads_are_bounded(self) -> None:
        self._allow()
        self.assertEqual(self._ask(*[read("notes.txt")] * 3, "Fini."), "Fini.")
        self.assertNotIn("<jarvis_tools>", self.runtime.prompts[3])


if __name__ == "__main__":
    unittest.main()
