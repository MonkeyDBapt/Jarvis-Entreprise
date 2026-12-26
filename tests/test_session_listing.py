from __future__ import annotations

import asyncio
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.client import HTTPConnection
from pathlib import Path

from jarvis.interfaces.api import ApiApplication, build_input, create_server
from jarvis.interfaces.ui import render, static_asset
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.pipeline import ProcessingPipeline


class FakeOrchestrator:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    async def run(self, request):
        if self.fail:
            raise RuntimeError("simulated runtime failure")
        return f"echo: {request.message}"


class SessionListingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "memory.sqlite3"
        self.store = SQLiteMemoryStore(self.db_path)
        self.retriever = SQLiteMemoryRetriever(self.db_path)
        self.memory = OperationalMemory(self.store, self.retriever)

    def tearDown(self) -> None:
        self.retriever.close()
        self.store.close()
        self.tempdir.cleanup()

    def _application(self, *, fail: bool = False) -> ApiApplication:
        return ApiApplication(
            pipeline_factory=lambda: ProcessingPipeline(
                interface_id="api",
                orchestrator_factory=lambda: FakeOrchestrator(fail=fail),
                memory=self.memory,
            )
        )

    def test_planning_is_not_forced_when_omitted(self) -> None:
        value = build_input({"message": "Bonjour"})
        self.assertNotIn("planning", value.payload)

    def test_explicit_planning_flag_is_preserved_and_validated(self) -> None:
        self.assertIs(build_input({"message": "Planifie", "planning": True}).payload["planning"], True)
        with self.assertRaises(ValueError):
            build_input({"message": "Planifie", "planning": "yes"})

    def test_session_listing_returns_only_persisted_conversations(self) -> None:
        self.memory.remember_exchange("session-a", "Premier sujet", "Réponse A")
        self.memory.remember_exchange("session-a", "Suite", "Réponse B")
        self.memory.remember_exchange("session-b", "Autre sujet", "Réponse C")

        sessions = asyncio.run(self._application().get_sessions())
        by_id = {item["session_id"]: item for item in sessions}
        self.assertEqual(set(by_id), {"session-a", "session-b"})
        self.assertEqual(by_id["session-a"]["title"], "Premier sujet")
        self.assertEqual(by_id["session-a"]["message_count"], 2)
        self.assertEqual(by_id["session-b"]["message_count"], 1)

    def test_session_history_exposes_separate_user_and_assistant_text(self) -> None:
        self.memory.remember_exchange("session-a", "Ligne 1\nJARVIS: contenu utilisateur", "Réponse")
        history = self.memory.session_history("session-a")
        self.assertEqual(history[0]["user"], "Ligne 1\nJARVIS: contenu utilisateur")
        self.assertEqual(history[0]["assistant"], "Réponse")

    def test_http_lists_sessions_and_reports_runtime_failure_as_500(self) -> None:
        self.memory.remember_exchange("session-a", "Sujet conservé", "Réponse conservée")
        patcher = patch("jarvis.pipeline.data_dir", return_value=Path(self.tempdir.name))
        patcher.start()
        application = ApiApplication(lambda: FakeOrchestrator(fail=True))
        server = create_server("127.0.0.1", 0, application=application)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("GET", "/v1/sessions")
            response = connection.getresponse()
            sessions_body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200, sessions_body)
            sessions = json.loads(sessions_body)["sessions"]
            self.assertTrue(any(item["session_id"] == "session-a" for item in sessions))

            body = json.dumps({"message": "Provoque une erreur", "session_id": "session-a"})
            connection.request(
                "POST",
                "/v1/requests",
                body=body,
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 500)
            self.assertIn("simulated runtime failure", json.loads(response.read())["error"])
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
            patcher.stop()

    def test_ui_does_not_force_planning_and_exposes_session_list(self) -> None:
        html = render()
        api_js = static_asset("js/api.js")[1].decode("utf-8")
        app_js = static_asset("js/app.js")[1].decode("utf-8")
        settings_js = static_asset("js/views/settings.js")[1].decode("utf-8")
        self.assertIn('type="module" src="/static/js/app.js"', html)
        self.assertIn('request("/v1/sessions")', api_js)
        self.assertNotIn("planning: true", app_js)
        self.assertIn("voice-toggle", html)
        self.assertIn("voice-toggle", settings_js)
        self.assertIn("speechSynthesis", static_asset("js/speech.js")[1].decode("utf-8"))



if __name__ == "__main__":
    unittest.main()
