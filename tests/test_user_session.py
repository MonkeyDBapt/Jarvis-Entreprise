"""Tests for the Phase 15.2 user-session boundary."""

import unittest

from jarvis.interfaces.contracts import InterfaceOutput
from jarvis.interfaces.session import UserSession


class TestUserSession(unittest.IsolatedAsyncioTestCase):
    async def test_session_id_is_stable_across_requests(self) -> None:
        session = UserSession(session_id="session-test")
        seen = []

        async def runner(value):
            seen.append(value)
            return InterfaceOutput(
                interface_id="cli-session",
                payload={"response": "ok"},
                request_id=value.request_id,
                session_id=value.session_id,
            )

        first = await session.send("bonjour", runner=runner)
        second = await session.send("suite", runner=runner)

        self.assertEqual(first.session_id, "session-test")
        self.assertEqual(second.session_id, "session-test")
        self.assertEqual([item.session_id for item in seen], ["session-test", "session-test"])
        self.assertNotEqual(seen[0].request_id, seen[1].request_id)
        self.assertEqual(session.request_count, 2)

    def test_exit_commands(self) -> None:
        session = UserSession(session_id="session-test")
        self.assertTrue(session.should_exit("/exit"))
        self.assertTrue(session.should_exit(" QUIT "))
        self.assertFalse(session.should_exit("continue"))

    async def test_task_id_is_forwarded(self) -> None:
        session = UserSession(session_id="session-test")
        captured = None

        async def runner(value):
            nonlocal captured
            captured = value
            return InterfaceOutput(
                interface_id="cli-session",
                payload={"response": "ok"},
                request_id=value.request_id,
                session_id=value.session_id,
            )

        await session.send("task", task_id="task-42", runner=runner)
        self.assertIsNotNone(captured)
        self.assertEqual(captured.payload["task_id"], "task-42")
        self.assertEqual(captured.session_id, "session-test")


if __name__ == "__main__":
    unittest.main()
