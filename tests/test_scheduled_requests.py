from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from jarvis.execution.scheduled_requests import MAX_SCHEDULED_REQUESTS, ScheduledRequests
from jarvis.interfaces.api import create_server


class ScheduledRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, "tasks.sqlite3")
        self.sent: list[tuple[str, str, str | None]] = []
        self.cancelled: list[str] = []
        self.error: str | None = None
        self.tasks = self._open()

    def _open(self) -> ScheduledRequests:
        tasks = ScheduledRequests(self.path, self._send, self.cancelled.append)
        self.addCleanup(tasks.store.close)
        return tasks

    def _send(self, task_id: str, message: str, agent_id: str | None) -> str | None:
        self.sent.append((task_id, message, agent_id))
        return self.error

    def _create(self, repeat: str | None = None, **values: object) -> str:
        first = datetime.now(timezone.utc) + timedelta(minutes=5)
        return str(self.tasks.create("Fais le point", values.get("first", first), repeat, "custom/veille")["id"])

    def _run_next(self, task_id: str) -> dict[str, object]:
        self.tasks.run_pending(now=datetime.fromisoformat(str(self.tasks.describe(task_id)["next_run_at"])))
        return self.tasks.describe(task_id)

    def test_single_task_runs_once(self) -> None:
        task_id = self._create()
        self.assertEqual(self.tasks.run_pending(), [])
        task = self._run_next(task_id)
        self.assertEqual(self.sent, [(task_id, "Fais le point", "custom/veille")])
        self.assertEqual((task["status"], task["next_run_at"]), ("succeeded", None))
        self.assertIsNotNone(task["last_run_at"])
        self.assertEqual(self.tasks.run_pending(now=datetime.now(timezone.utc) + timedelta(days=9)), [])

    def test_recurring_task_keeps_its_time_and_skips_missed_runs(self) -> None:
        first = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=5)
        task_id = self._create("daily", first=first)
        self.tasks.run_pending(now=first + timedelta(days=3, hours=1))
        following = datetime.fromisoformat(str(self.tasks.describe(task_id)["next_run_at"]))
        self.assertEqual(len(self.sent), 1)
        local, expected = following.astimezone(), first.astimezone()
        self.assertEqual((local.hour, local.minute), (expected.hour, expected.minute))
        self.assertGreater(following, first + timedelta(days=3, hours=1))

    @unittest.skipUnless(hasattr(time, "tzset"), "needs a process time zone")
    def test_daily_time_survives_a_clock_change(self) -> None:
        with patch.dict(os.environ, {"TZ": "Europe/Paris"}):
            time.tzset()
            try:
                first = datetime(2027, 3, 27, 8).astimezone()
                task_id = self._create("daily", first=first)
                self.tasks.run_pending(now=first)
                following = datetime.fromisoformat(str(self.tasks.describe(task_id)["next_run_at"]))
                self.assertEqual(following, datetime(2027, 3, 28, 6, tzinfo=timezone.utc))
            finally:
                os.environ.pop("TZ")
                time.tzset()

    def test_recurring_task_stops_after_three_failures_in_a_row(self) -> None:
        task_id = self._create("hourly")
        self.error = "panne"
        self.assertEqual(self._run_next(task_id)["status"], "active")
        self.error = None
        self._run_next(task_id)
        self.error = "panne"
        self.assertEqual([self._run_next(task_id)["status"] for _ in range(3)], ["active", "active", "failed"])
        self.assertEqual(self.tasks.describe(task_id)["last_error"], "panne")
        self.tasks.resume(task_id)
        self.assertEqual(self.tasks.describe(task_id)["status"], "active")

    def test_pause_and_removal_stop_a_running_task(self) -> None:
        for action, expected in (("pause", "paused"), ("remove", None)):
            task_id = self._create("hourly")
            with patch.object(self.tasks, "_send", lambda *_: getattr(self.tasks, action)(task_id)):
                self.tasks.run_pending(now=datetime.now(timezone.utc) + timedelta(minutes=6))
            self.assertIn(task_id, self.cancelled)
            if expected is None:
                with self.assertRaises(KeyError):
                    self.tasks.describe(task_id)
            else:
                self.assertEqual(self.tasks.describe(task_id)["status"], expected)

    def test_interrupted_run_is_not_replayed_at_start(self) -> None:
        single, recurring = self._create(), self._create("hourly")
        later = datetime.now(timezone.utc) + timedelta(minutes=6)
        for task_id in (single, recurring):
            self.tasks.store.claim(task_id, later)
        restarted = self._open()
        restarted._recover_interrupted()
        self.assertEqual(restarted.describe(single)["status"], "paused")
        self.assertEqual(restarted.describe(recurring)["status"], "active")
        self.assertIn("Interrompue", str(restarted.describe(recurring)["last_error"]))
        self.assertEqual(self.sent, [])

    def test_limits(self) -> None:
        for arguments in (("", None), ("x" * 4_001, None), ("ok", "minutely")):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                self.tasks.create(arguments[0], datetime.now(timezone.utc) + timedelta(hours=1), arguments[1], None)
        with self.assertRaises(ValueError):
            self._create(first=datetime.now(timezone.utc) - timedelta(minutes=1))
        for _ in range(MAX_SCHEDULED_REQUESTS):
            self._create()
        with self.assertRaisesRegex(ValueError, "Limite"):
            self._create()


class ScheduledRequestApiTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict(os.environ, {"JARVIS_DATA_DIR": directory.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.server = create_server("127.0.0.1", 0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def _call(self, method: str, path: str = "", body: object = None, **headers: str) -> dict[str, object]:
        data = None if body is None else json.dumps(body).encode()
        request = Request(
            f"http://127.0.0.1:{self.server.server_port}/v1/tasks{path}", data=data, method=method,
            headers={"Content-Type": "application/json", **headers},
        )
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read())

    def test_task_lifecycle(self) -> None:
        first = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        task = self._call("POST", body={"message": "Bonjour", "first_run_at": first, "repeat": "daily"})["task"]
        self.assertEqual([item["id"] for item in self._call("GET")["tasks"]], [task["id"]])
        self.assertEqual(self._call("POST", f"/{task['id']}/pause")["task"]["status"], "paused")
        self.assertEqual(self._call("POST", f"/{task['id']}/resume")["task"]["status"], "active")
        self._call("DELETE", f"/{task['id']}")
        self.assertEqual(self._call("GET")["tasks"], [])

    def test_refusals(self) -> None:
        for expected, method, path, body, headers in (
            (400, "POST", "", {"message": "Bonjour", "first_run_at": "demain"}, {}),
            (400, "POST", "", {"message": "Bonjour"}, {}),
            (404, "POST", "/inconnue/pause", None, {}),
            (404, "DELETE", "/inconnue", None, {}),
            (403, "GET", "", None, {"Origin": "https://exemple.test"}),
        ):
            with self.subTest(path=path, body=body), self.assertRaises(HTTPError) as raised:
                self._call(method, path, body, **headers)
            self.assertEqual(raised.exception.code, expected)
            raised.exception.close()

    def test_run_is_unattended(self) -> None:
        seen: list[bool] = []

        class Pipeline:
            async def process(self, value):
                from jarvis.core.run_control import current_run
                from jarvis.interfaces.contracts import InterfaceOutput

                seen.append(current_run().unattended)
                return InterfaceOutput(interface_id="api", payload={"response": "ok"}, session_id=value.session_id)

            def close(self) -> None:
                pass

        application = self.server.application
        application._pipeline_factory = Pipeline
        self.assertIsNone(application._send_scheduled("tache-1", "Bonjour", None))
        self.assertEqual(seen, [True])


if __name__ == "__main__":
    unittest.main()
