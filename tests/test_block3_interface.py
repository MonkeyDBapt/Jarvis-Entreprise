from __future__ import annotations

import asyncio
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from jarvis.interfaces.api import ApiApplication, create_server
from jarvis.interfaces.ui import render, static_asset
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline


class FakeRuntime:
    def chat(self, message: str, **kwargs: object) -> str:
        return f"Réponse JARVIS: {message}"


class Block3InterfaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        db = Path(self.tempdir.name) / "memory.sqlite3"
        memory = OperationalMemory(SQLiteMemoryStore(db), SQLiteMemoryRetriever(db))
        self.memory = memory
        self.application = ApiApplication(
            pipeline_factory=lambda: ProcessingPipeline(
                interface_id="api",
                orchestrator_factory=lambda: JarvisOrchestrator(runtime=FakeRuntime()),
                memory=memory,
            )
        )

    async def asyncTearDown(self) -> None:
        try:
            self.memory.close()
        finally:
            self.tempdir.cleanup()

    async def test_session_memory_and_identity_fields(self) -> None:
        first = await self.application.handle_request({
            "message": "Mon prénom est Bapt",
            "session_id": "s1",
            "user_id": "u1",
            "project_id": "p1",
        })
        second = await self.application.handle_request({
            "message": "Quel est mon prénom ?",
            "session_id": "s1",
            "user_id": "u1",
            "project_id": "p1",
        })
        self.assertTrue(first.success)
        self.assertTrue(second.success)
        self.assertEqual(second.user_id, "u1")
        self.assertEqual(second.project_id, "p1")

        history = await self.application.get_session_history("s1")
        self.assertEqual(len(history), 2)
        self.assertIn("Mon prénom est Bapt", history[0]["content"])
        self.assertIn("Quel est mon prénom ?", history[1]["content"])

    def test_http_surface(self) -> None:
        server = create_server("127.0.0.1", 0, application=self.application)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            html = response.read().decode("utf-8")
            self.assertEqual(html, render())
            self.assertIn("Nouvelle conversation", html)
            self.assertIn('id="session-list"', html)
            self.assertIn('type="module" src="/static/js/app.js"', html)
            app_js = static_asset("js/app.js")[1].decode("utf-8")
            api_js = static_asset("js/api.js")[1].decode("utf-8")
            self.assertIn("restoreSession", app_js)
            self.assertIn('request("/v1/sessions")', api_js)
            connection.request("GET", "/health")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
