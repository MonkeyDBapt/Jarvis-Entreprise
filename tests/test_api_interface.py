import asyncio
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from jarvis.interfaces.api import ApiApplication, build_input, build_request, create_server
from jarvis.interfaces.ui import INTERFACE_ID as UI_INTERFACE_ID, render
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline


class FakeRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return f"Réponse JARVIS: {message}"


class ApiInterfaceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        db = Path(self.tempdir.name) / "memory.sqlite3"
        self.memory = OperationalMemory(SQLiteMemoryStore(db), SQLiteMemoryRetriever(db))
        self.runtime = FakeRuntime()

        def pipeline_factory() -> ProcessingPipeline:
            return ProcessingPipeline(
                interface_id="api",
                orchestrator_factory=lambda: JarvisOrchestrator(runtime=self.runtime),
                memory=self.memory,
            )

        self.application = ApiApplication(pipeline_factory=pipeline_factory)

    async def asyncTearDown(self) -> None:
        self.tempdir.cleanup()

    def test_build_input_and_request_preserve_contract_fields(self) -> None:
        value = build_input({
            "message": "Bonjour",
            "model": "test-model",
            "session_id": "session-1",
            "task_id": "task-1",
            "request_id": "request-1",
            "correlation_id": "corr-1",
        })
        request = build_request(value)

        self.assertEqual(value.interface_id, "api")
        self.assertEqual(value.request_id, "request-1")
        self.assertEqual(request.message, "Bonjour")
        self.assertEqual(request.model, "test-model")
        self.assertEqual(request.session_id, "session-1")
        self.assertEqual(request.task_id, "task-1")
        self.assertEqual(request.correlation_id, "corr-1")

    async def test_application_uses_operational_pipeline(self) -> None:
        output = await self.application.handle_request({
            "message": "Bonjour",
            "request_id": "r1",
            "session_id": "session-1",
            "model": "test-model",
        })

        self.assertTrue(output.success)
        self.assertEqual(output.request_id, "r1")
        self.assertEqual(output.session_id, "session-1")
        self.assertEqual(output.payload["response"], "Réponse JARVIS: Bonjour")
        self.assertEqual(len(self.runtime.calls), 1)
        self.assertEqual(self.runtime.calls[0]["model"], "test-model")

    async def test_application_reuses_memory_for_same_session(self) -> None:
        first = await self.application.handle_request({
            "message": "Mon prénom est Bapt",
            "session_id": "session-memory",
            "model": "test-model",
        })
        second = await self.application.handle_request({
            "message": "Quel est mon prénom ?",
            "session_id": "session-memory",
            "model": "test-model",
        })

        self.assertTrue(first.success)
        self.assertTrue(second.success)
        self.assertIn("<jarvis_memory_context>", self.runtime.calls[1]["message"])
        self.assertIn("Mon prénom est Bapt", self.runtime.calls[1]["message"])

    async def test_application_rejects_missing_message(self) -> None:
        output = await self.application.handle_request({"request_id": "r2"})

        self.assertFalse(output.success)
        self.assertEqual(output.request_id, "r2")
        self.assertIn("message", output.error or "")

    def test_http_health_and_browser_interface_endpoints(self) -> None:
        server = create_server("127.0.0.1", 0, application=self.application)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)

            connection.request("GET", "/")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
            html = response.read().decode("utf-8")
            self.assertIn("JARVIS Enterprise", html)
            self.assertIn("/v1/requests", html)
            self.assertIn("Nouvelle session", html)
            self.assertEqual(UI_INTERFACE_ID, "ui")
            self.assertEqual(html, render())

            connection.request("GET", "/health")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            health = json.loads(response.read())
            self.assertEqual(health["status"], "ok")
            self.assertEqual(health["interface"], "api")

            body = json.dumps({
                "message": "Bonjour",
                "request_id": "r3",
                "session_id": "session-http",
            })
            connection.request(
                "POST",
                "/v1/requests",
                body=body,
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            result = json.loads(response.read())
            self.assertEqual(result["request_id"], "r3")
            self.assertEqual(result["session_id"], "session-http")
            self.assertEqual(result["payload"]["response"], "Réponse JARVIS: Bonjour")
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_http_rejects_invalid_json(self) -> None:
        server = create_server("127.0.0.1", 0, application=self.application)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request(
                "POST",
                "/v1/requests",
                body="{invalid",
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            self.assertIn("invalid JSON", response.read().decode())
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
