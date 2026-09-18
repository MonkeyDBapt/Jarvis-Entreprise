from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.agents import create_first_operational_agent
from jarvis.interfaces.contracts import InterfaceInput
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline


class FakeRuntime:
    def chat(self, message: str, **kwargs) -> str:
        return f"réponse simulée: {message}"


class Phase156OperationalAgentTests(unittest.TestCase):
    def test_first_operational_agent_is_registered_controlled_and_executable(self):
        orchestrator = JarvisOrchestrator(runtime=FakeRuntime())
        agent = create_first_operational_agent(orchestrator)

        agent.prepare()

        self.assertEqual(agent.definition.id, "jarvis-assistant")
        self.assertTrue(orchestrator.lifecycle.is_active(agent.definition.id))
        self.assertTrue(
            orchestrator.capability_assignment.has_capability(
                agent.definition.id, "response"
            )
        )
        self.assertTrue(
            orchestrator.can_execute_capability(
                agent.definition.id, agent.definition.id, "response"
            )
        )
        self.assertEqual(agent.execute_capability("bonjour"), "bonjour")

    def test_first_operational_agent_runs_through_pipeline_and_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            memory = OperationalMemory(
                SQLiteMemoryStore(database),
                SQLiteMemoryRetriever(database),
            )
            pipeline = ProcessingPipeline(
                "test",
                orchestrator_factory=lambda: JarvisOrchestrator(runtime=FakeRuntime()),
                memory=memory,
            )
            value = InterfaceInput(
                interface_id="test",
                payload={"message": "bonjour"},
                session_id="session-156",
            )

            output = __import__("asyncio").run(pipeline.process(value))

            self.assertTrue(output.success)
            self.assertIn("<jarvis_user_message>\nbonjour\n</jarvis_user_message>", output.payload["response"])
            self.assertEqual(output.session_id, "session-156")
            self.assertIn("Utilisateur: bonjour", memory.build_context("session-156", "bonjour"))
            memory.close()


if __name__ == "__main__":
    unittest.main()
