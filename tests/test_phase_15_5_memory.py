from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Agent
from jarvis.interfaces.contracts import InterfaceInput
from jarvis.core.memory import Memory, MemoryType
from jarvis.interfaces.memory_retriever import MemorySearchResult
from jarvis.memory import (
    OperationalMemory,
    SQLiteMemoryRetriever,
    SQLiteMemoryStore,
    UserContextCategory,
    UserContextItem,
    UserContextMemory,
)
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

    def test_session_scope_is_namespaced_and_public_session_id_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            memory = OperationalMemory(store, retriever)
            try:
                saved = memory.remember_exchange("session-namespace", "Question", "Réponse")
                self.assertTrue(saved.scope.startswith("operational-session-v2:"))
                self.assertEqual(saved.metadata["scope_version"], 2)
                self.assertEqual(saved.metadata["session_id"], "session-namespace")
                self.assertEqual(memory.list_sessions()[0]["session_id"], "session-namespace")
                self.assertEqual(memory.session_history("session-namespace")[0]["user"], "Question")
            finally:
                memory.close()

    def test_user_scope_collision_never_enters_operational_context(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            operational = OperationalMemory(store, retriever)
            user_context = UserContextMemory(store, retriever)
            try:
                user_context.remember(
                    UserContextItem(
                        "Secret Alice",
                        UserContextCategory.PROFILE,
                        "alice",
                        sensitive=True,
                    ),
                    allow_sensitive=True,
                )
                self.assertEqual(operational.build_context("user:alice", "Secret"), "")
                operational.remember_exchange("user:alice", "Question privée", "Réponse privée")
                context = operational.build_context("user:alice", "Question")
                self.assertIn("Question privée", context)
                self.assertNotIn("Secret Alice", context)
            finally:
                retriever.close()
                store.close()

    def test_operational_memory_rejects_retriever_results_outside_its_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            user_memory = Memory(
                id="user-memory",
                content="Private user context",
                memory_type=MemoryType.LONG_TERM,
                scope="user:alice",
                metadata={"context_domain": "user", "user_id": "alice", "source": "phase-15.5"},
            )
            store.save(user_memory)
            from unittest.mock import patch
            with patch.object(
                retriever,
                "search",
                return_value=[MemorySearchResult(memory=user_memory, score=1.0)],
            ):
                operational = OperationalMemory(store, retriever)
                self.assertEqual(operational.build_context("session-x", "Private"), "")
            retriever.close()
            store.close()

    def test_legacy_operational_session_remains_readable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            store.save(Memory(
                id="legacy-exchange",
                content="Utilisateur: Ancienne question\\nJARVIS: Ancienne réponse",
                memory_type=MemoryType.SHORT_TERM,
                scope="legacy-session",
                metadata={
                    "source": "phase-15.5",
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "user_message": "Ancienne question",
                    "assistant_response": "Ancienne réponse",
                },
            ))
            operational = OperationalMemory(store, retriever)
            try:
                self.assertIn("Ancienne question", operational.build_context("legacy-session", "Ancienne"))
                self.assertEqual(operational.session_history("legacy-session")[0]["assistant"], "Ancienne réponse")
            finally:
                operational.close()

    def test_delete_session_removes_operational_records_but_preserves_user_context(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            retriever = SQLiteMemoryRetriever(path)
            operational = OperationalMemory(store, retriever)
            user_context = UserContextMemory(store, retriever)
            try:
                user_memory = user_context.remember(
                    UserContextItem("Profil Alice", UserContextCategory.PROFILE, "alice")
                )
                operational.remember_exchange("user:alice", "Nouvelle question", "Nouvelle réponse")
                store.save(Memory(
                    id="legacy-session-exchange",
                    content="Utilisateur: Ancienne question\\nJARVIS: Ancienne réponse",
                    memory_type=MemoryType.SHORT_TERM,
                    scope="user:alice",
                    metadata={
                        "source": "phase-15.5",
                        "created_at": "2026-01-01T00:00:00+00:00",
                        "user_message": "Ancienne question",
                        "assistant_response": "Ancienne réponse",
                    },
                ))

                self.assertEqual(operational.delete_session("user:alice"), 2)
                self.assertIsNotNone(store.get(user_memory.id))
                self.assertEqual(operational.session_history("user:alice"), [])
            finally:
                retriever.close()
                store.close()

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
