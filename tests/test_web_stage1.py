import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.interfaces.api import ApiApplication, build_input
from jarvis.interfaces.contracts import InterfaceOutput
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore


class WebStage1Tests(unittest.TestCase):
    def test_api_does_not_force_planning(self) -> None:
        value = build_input({"message": "Bonjour"})
        self.assertIsNone(value.payload["planning"])

        value = build_input({"message": "Fais un plan en deux étapes"})
        self.assertIsNone(value.payload["planning"])

        value = build_input({"message": "Bonjour", "planning": False})
        self.assertFalse(value.payload["planning"])

    def test_session_history_exposes_user_and_assistant_roles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            memory = OperationalMemory(store, SQLiteMemoryRetriever(path))
            memory.remember_exchange("session-1", "Bonjour", "Bonjour, je suis JARVIS.")

            messages = memory.session_history("session-1")

            self.assertEqual([item["role"] for item in messages], ["user", "assistant"])
            self.assertEqual(messages[0]["content"], "Bonjour")
            self.assertEqual(messages[1]["content"], "Bonjour, je suis JARVIS.")
            memory.close()

    def test_persisted_sessions_are_listed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.sqlite3"
            store = SQLiteMemoryStore(path)
            memory = OperationalMemory(store, SQLiteMemoryRetriever(path))
            memory.remember_exchange("session-a", "A", "B")
            memory.remember_exchange("session-b", "C", "D")

            sessions = memory.sessions()

            self.assertEqual(
                {item["session_id"] for item in sessions},
                {"session-a", "session-b"},
            )
            memory.close()

    def test_runtime_failure_is_not_classified_as_validation(self) -> None:
        class FailingPipeline:
            def close(self) -> None:
                return None

            async def process(self, value):
                raise RuntimeError("provider unavailable")

        application = ApiApplication(pipeline_factory=FailingPipeline)
        output = asyncio.run(application.handle_request({"message": "Bonjour"}))

        self.assertFalse(output.success)
        self.assertEqual(output.metadata["error_type"], "runtime")
        self.assertEqual(output.metadata["exception_type"], "RuntimeError")


if __name__ == "__main__":
    unittest.main()
