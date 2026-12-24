"""Regression tests for defects reproduced against a running JARVIS server."""

from __future__ import annotations

import asyncio
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from jarvis import __version__
from jarvis.interfaces.api import ApiApplication, create_server
from jarvis.interfaces.session import run_session
from jarvis.interfaces.web import main as web_main
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore
from jarvis.missions import MissionStepSpec
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.pipeline import register_declared_agents
from jarvis.runtime import HermesAdapter, bind_port


class FakeRuntime:
    """Answer planner prompts with a canned plan and echo every other prompt."""

    def __init__(self, plan: dict | None = None) -> None:
        self.plan = plan
        self.prompts: list[str] = []

    def chat(self, message: str, **_kwargs) -> str:
        self.prompts.append(message)
        if message.startswith("Return ONLY valid JSON"):
            return json.dumps(self.plan) if self.plan else "pas de plan"
        return f"réponse {len(self.prompts)}"


class IsolatedDataCase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        environment = patch.dict(os.environ, {"JARVIS_DATA_DIR": directory.name})
        environment.start()
        self.addCleanup(environment.stop)


class ServerIdentityTests(IsolatedDataCase):
    def test_port_held_by_an_older_server_is_refused(self) -> None:
        """Older versions set SO_REUSEADDR, which Windows treats as port sharing."""
        old = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.addCleanup(old.server_close)
        with self.assertRaises(OSError):
            create_server("127.0.0.1", old.server_port).server_close()

    def test_two_current_servers_cannot_share_a_port(self) -> None:
        first = create_server("127.0.0.1", 0)
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            create_server("127.0.0.1", first.server_port).server_close()

    def test_invalid_model_registry_does_not_hide_other_resources(self) -> None:
        (self.directory / "models.json").write_text("{", encoding="utf-8")
        application = ApiApplication(memory_api_host="127.0.0.1")
        self.addCleanup(application.close)
        warnings: list[str] = []
        kinds = {item["kind"] for item in application.get_resources(warnings)}
        self.assertTrue({"agent", "tool", "capability"} <= kinds)
        self.assertEqual(len(warnings), 1)

    def test_unknown_agent_error_is_readable(self) -> None:
        orchestrator = JarvisOrchestrator(FakeRuntime())
        with self.assertRaisesRegex(KeyError, "n'existe pas ou est désactivé"):
            orchestrator.resolve_agent(OrchestrationRequest(message="ok", agent_id="absent"))

    def test_declared_versions_match(self) -> None:
        pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', pyproject)


class RequestOriginTests(IsolatedDataCase):
    def setUp(self) -> None:
        super().setUp()
        self.runtime = FakeRuntime()
        self.application = ApiApplication(memory_api_host="127.0.0.1")
        self.application._runtime_services.hermes_adapter = self.runtime
        self.server = create_server("127.0.0.1", 0, application=self.application)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method: str, path: str, body: object = None, headers: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            connection.request(method, path, body=data, headers=headers or {})
            response = connection.getresponse()
            raw = response.read()
            is_json = "json" in response.getheader("Content-Type", "")
            return response.status, json.loads(raw) if is_json else raw
        finally:
            connection.close()

    def test_another_website_cannot_submit_a_request(self) -> None:
        status, _ = self.call(
            "POST", "/v1/requests", {"message": "ordre caché"},
            {"Origin": "https://evil.example", "Content-Type": "text/plain"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.runtime.prompts, [])

    def test_dns_rebinding_cannot_read_conversations(self) -> None:
        status, _ = self.call("GET", "/v1/sessions", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_same_origin_and_non_browser_clients_still_work(self) -> None:
        origin = f"http://127.0.0.1:{self.server.server_port}"
        for headers in ({}, {"Origin": origin}):
            with self.subTest(headers=headers):
                status, payload = self.call("POST", "/v1/requests", {"message": "Bonjour"}, headers)
                self.assertEqual(status, 200, payload)

    def test_owner_can_trust_a_reverse_proxy_origin(self) -> None:
        headers = {"Origin": "https://jarvis.example.com", "Host": "jarvis.example.com"}
        self.assertEqual(self.call("POST", "/v1/requests", {"message": "x"}, headers)[0], 403)
        with patch.dict(os.environ, {"JARVIS_TRUSTED_ORIGINS": "https://jarvis.example.com/"}):
            self.assertEqual(self.call("POST", "/v1/requests", {"message": "x"}, headers)[0], 200)

    def test_history_accepts_percent_encoded_session_ids(self) -> None:
        self.call("POST", "/v1/requests", {"message": "Bonjour", "session_id": "réunion du lundi"})
        _, payload = self.call("GET", f"/v1/sessions/{quote('réunion du lundi')}/messages")
        self.assertEqual([item["user"] for item in payload["messages"]], ["Bonjour"])

    def test_query_string_does_not_hide_pages(self) -> None:
        for path in ("/?source=raccourci", "/health?x=1"):
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path)[0], 200)

    def test_invalid_task_id_is_a_client_error(self) -> None:
        self.assertEqual(self.call("POST", "/v1/requests", {"message": "x", "task_id": 12})[0], 400)


class MissionResumeTests(IsolatedDataCase):
    def test_resume_finds_the_declared_agents(self) -> None:
        application = ApiApplication(memory_api_host="127.0.0.1")
        self.addCleanup(application.close)
        services = application._runtime_services
        services.hermes_adapter = FakeRuntime()
        mission = services.mission_manager.create_mission(
            "Préparer un résumé",
            (MissionStepSpec(
                id="s1", objective="Résumer", prompt="Résume", replay_safe=True,
                metadata={"agent_id": "jarvis-assistant"},
            ),),
            owner_id="local-user",
        )
        with redirect_stdout(io.StringIO()):
            resumed = asyncio.run(application.resume_mission(mission.id))
        self.assertEqual(resumed["mission"]["status"], "completed")


class GeneratedPlanTests(IsolatedDataCase):
    def run_plan(self, runtime: FakeRuntime) -> str:
        orchestrator = JarvisOrchestrator(runtime)
        register_declared_agents(orchestrator)
        with redirect_stdout(io.StringIO()):
            return asyncio.run(orchestrator.run(OrchestrationRequest("Cherche puis rédige", planning=True)))

    def test_plan_naming_unknown_agents_still_runs(self) -> None:
        runtime = FakeRuntime({"steps": [
            {"id": "a", "objective": "o", "prompt": "cherche", "role": "analyst",
             "required_capabilities": ["analysis"], "pole_id": "inconnu"},
            {"id": "b", "objective": "o", "prompt": "rédige", "agent_id": "writer", "depends_on": ["a"]},
        ]})
        self.assertEqual(self.run_plan(runtime), "[a]\nréponse 2\n\n[b]\nréponse 3")
        self.assertIn("general assistant", runtime.prompts[0])

    def test_unauthorized_capability_step_stays_refused(self) -> None:
        runtime = FakeRuntime({"steps": [
            {"id": "a", "objective": "o", "prompt": "p", "capability_id": "calculator",
             "capability_payload": "1+1", "role": "analyst"},
        ]})
        with self.assertRaises(LookupError):
            self.run_plan(runtime)

    def test_default_plan_does_not_show_an_internal_label(self) -> None:
        self.assertEqual(self.run_plan(FakeRuntime()), "réponse 2")


class ConversationMemoryTests(IsolatedDataCase):
    def test_follow_up_without_shared_words_keeps_the_previous_exchange(self) -> None:
        path = self.directory / "memory.sqlite3"
        memory = OperationalMemory(SQLiteMemoryStore(path), SQLiteMemoryRetriever(path))
        self.addCleanup(memory.close)
        for index in range(6):
            memory.remember_exchange("s", f"question{index}", "x" * 10_000 if index == 5 else "ok")

        lines = memory.build_context("s", "et pourquoi ?", limit=5).split("[conversation] ")[1:]
        self.assertEqual(
            [line.splitlines()[0] for line in lines],
            ["Utilisateur: question3", "Utilisateur: question4", "Utilisateur: question5"],
        )
        self.assertLess(len(lines[-1]), 4_100)

        related = memory.build_context("s", "question0", limit=5)
        self.assertTrue(related.startswith("[conversation] Utilisateur: question0"))
        self.assertEqual(memory.build_context("autre", "question0", limit=5), "")


class HermesProcessTests(IsolatedDataCase):
    def adapter(self, runner: str) -> HermesAdapter:
        (self.directory / "run_agent.py").write_text(runner, encoding="utf-8")
        package = self.directory / "hermes_cli"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "config.py").write_text("def load_config_readonly():\n    return {}\n", encoding="utf-8")
        launcher = self.directory / "uv"
        # Like uv, stay the parent of the Python process instead of replacing it.
        launcher.write_text(f'#!/bin/sh\nshift 4\n"{sys.executable}" "$@"\nexit $?\n', encoding="utf-8")
        launcher.chmod(0o755)
        return HermesAdapter(hermes_dir=self.directory, uv_executable=str(launcher))

    @unittest.skipIf(os.name == "nt", "utilise un lanceur shell POSIX")
    def test_timeout_also_stops_the_bridge_process(self) -> None:
        marker = self.directory / "finished"
        adapter = self.adapter(
            "import time, pathlib\n"
            "class AIAgent:\n"
            "    def __init__(self, **kwargs): pass\n"
            "    def run_conversation(self, **kwargs):\n"
            "        time.sleep(3)\n"
            f"        pathlib.Path({str(marker)!r}).write_text('x')\n"
            "        return {}\n"
        )
        with patch("jarvis.runtime.hermes_adapter.BRIDGE_DEADLINE_GRACE_SECONDS", 0.5):
            with self.assertRaises(TimeoutError):
                adapter.chat("lent", timeout=1)
        time.sleep(3)
        self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "utilise un lanceur shell POSIX")
    def test_null_response_is_not_displayed_as_none(self) -> None:
        adapter = self.adapter(
            "class AIAgent:\n"
            "    def __init__(self, **kwargs): pass\n"
            "    def run_conversation(self, **kwargs): return {'final_response': None}\n"
        )
        self.assertEqual(adapter.chat("x", timeout=20), "")

    def test_missing_uv_gives_an_actionable_message(self) -> None:
        (self.directory / "run_agent.py").write_text("", encoding="utf-8")
        adapter = HermesAdapter(hermes_dir=self.directory, uv_executable=str(self.directory / "absent"))
        with self.assertRaisesRegex(RuntimeError, "JARVIS_UV"):
            adapter.chat("x")


class LaunchTests(IsolatedDataCase):
    def test_busy_port_is_reported_without_traceback(self) -> None:
        application = ApiApplication(memory_api_host="127.0.0.1")
        server = create_server("127.0.0.1", 0, application=application)
        self.addCleanup(server.server_close)
        output = io.StringIO()
        with patch("jarvis.interfaces.web.create_server", side_effect=OSError(98, "Address already in use")):
            with redirect_stdout(output):
                self.assertEqual(web_main(["--port", str(server.server_port)]), 1)
        self.assertIn("impossible d'écouter", output.getvalue())

    def test_invalid_port_variable_is_explained(self) -> None:
        for value in ("abc", "70000"):
            with self.subTest(value=value), patch.dict(os.environ, {"JARVIS_PORT": value}):
                with self.assertRaisesRegex(SystemExit, "JARVIS_PORT"):
                    bind_port()

    def test_session_survives_a_failed_request(self) -> None:
        answers = iter(["bonjour", "/exit"])
        printed: list[str] = []
        with patch("jarvis.interfaces.session.run_cli", side_effect=RuntimeError("panne")):
            code = run_session(["--session-id", "s1"], input_fn=lambda _: next(answers), output_fn=printed.append)
        self.assertEqual(code, 0)
        self.assertIn("JARVIS session: s1", printed)
        self.assertIn("JARVIS error: panne", printed)


if __name__ == "__main__":
    unittest.main()
