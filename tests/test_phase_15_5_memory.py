from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Agent
from jarvis.interfaces.contracts import InterfaceInput
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.pipeline import ProcessingPipeline


class FakeOrchestrator:
    def __init__(self) -> None:
        self.memory_context_injector = None
        self.agent = None

    def register_agent(self, agent: Agent) -> None:
        self.agent = agent

    async def run(self, request) -> str:
        context = ""
        if self.memory_context_injector is not None:
            context = self.memory_context_injector.build_context(request.message).text
        return f"response:{context}" if context else "response:first"


class OperationalMemoryTests(unittest.TestCase):
    def test_exchange_is_persisted_and_retrieved_in_same_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            memory = OperationalMemory(store, retriever)

            memory.remember_exchange("session-1", "Mon projet est JARVIS", "Je m'en souviens.")

            context = memory.build_context("session-1", "JARVIS", limit=5)
            other_context = memory.build_context("session-2", "JARVIS", limit=5)

            self.assertIn("Mon projet est JARVIS", context)
            self.assertEqual(other_context, "")
            self.assertEqual(store.count(), 1)
            memory.close()

    def test_pipeline_reuses_memory_on_second_request(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            memory = OperationalMemory(SQLiteMemoryStore(path), SQLiteMemoryRetriever(path))
            created = []

            def factory() -> FakeOrchestrator:
                instance = FakeOrchestrator()
                created.append(instance)
                return instance

            pipeline = ProcessingPipeline("cli", factory, memory)

            first = InterfaceInput(
                interface_id="cli",
                payload={"message": "Mon projet est JARVIS"},
                session_id="session-1",
            )
            second = InterfaceInput(
                interface_id="cli",
                payload={"message": "Que sais-tu de JARVIS ?"},
                session_id="session-1",
            )

            first_output = asyncio.run(pipeline.process(first))
            second_output = asyncio.run(pipeline.process(second))

            self.assertTrue(first_output.success)
            self.assertTrue(second_output.success)
            self.assertIn("Mon projet est JARVIS", second_output.payload["response"])
            self.assertEqual(len(created), 2)
            memory.close()


if __name__ == "__main__":
    unittest.main()
