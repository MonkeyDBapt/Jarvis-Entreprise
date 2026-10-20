from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.interfaces.contracts import InterfaceInput
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline


class FakeRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return f"Réponse JARVIS: {message}"


class Phase157UserScenariosTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        db = Path(self.tempdir.name) / "memory.sqlite3"
        memory = OperationalMemory(SQLiteMemoryStore(db), SQLiteMemoryRetriever(db))
        self.runtime = FakeRuntime()

        def make_orchestrator() -> JarvisOrchestrator:
            return JarvisOrchestrator(runtime=self.runtime)

        self.pipeline = ProcessingPipeline(
            interface_id="test-interface",
            orchestrator_factory=make_orchestrator,
            memory=memory,
        )

    async def asyncTearDown(self) -> None:
        try:
            assert self.pipeline.memory is not None
            self.pipeline.memory.close()
        finally:
            self.tempdir.cleanup()

    async def test_new_user_request_completes_full_operational_path(self) -> None:
        result = await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-a",
                correlation_id="corr-a",
                payload={"message": "Bonjour JARVIS", "model": "test-model"},
            )
        )

        self.assertTrue(result.success)
        self.assertIn("<jarvis_user_message>\nBonjour JARVIS\n</jarvis_user_message>", result.payload["response"])
        self.assertEqual(len(self.runtime.calls), 1)
        self.assertEqual(self.runtime.calls[0]["model"], "test-model")

    async def test_follow_up_request_reuses_session_memory(self) -> None:
        first = await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-b",
                payload={"message": "Mon prénom est Bapt", "model": "test-model"},
            )
        )
        second = await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-b",
                payload={"message": "Quel est mon prénom ?", "model": "test-model"},
            )
        )

        self.assertTrue(first.success)
        self.assertTrue(second.success)
        self.assertIn("<jarvis_memory_context>", self.runtime.calls[1]["message"])
        self.assertIn("Mon prénom est Bapt", self.runtime.calls[1]["message"])

    async def test_sessions_are_isolated(self) -> None:
        await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-c",
                payload={"message": "Secret session C", "model": "test-model"},
            )
        )
        result = await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-d",
                payload={"message": "Nouvelle session", "model": "test-model"},
            )
        )

        self.assertTrue(result.success)
        self.assertNotIn("Secret session C", self.runtime.calls[-1]["message"])

    async def test_invalid_user_input_returns_controlled_failure(self) -> None:
        result = await self.pipeline.process(
            InterfaceInput(
                interface_id="test-interface",
                session_id="session-e",
                payload={"message": "   "},
            )
        )

        self.assertFalse(result.success)
        self.assertEqual(result.payload, {})
        self.assertIn("message must be a non-empty string", result.error or "")


if __name__ == "__main__":
    unittest.main()
