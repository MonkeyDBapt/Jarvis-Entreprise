from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from jarvis.doctor import check_hermes
from jarvis.interfaces import ui
from jarvis.runtime import HermesAdapter, HermesChatError

BRIDGE = Path(__file__).resolve().parents[1] / "src/jarvis/runtime/hermes_bridge.py"


class _Ollama:
    """Local server answering the few Ollama routes used by the bridge."""

    def __init__(self, context: int, model: str = "qwen3.5:2b") -> None:
        self.loaded = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _send(self, status: int, payload: object) -> None:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())

            def do_GET(self) -> None:
                if self.path == "/api/ps":
                    loaded = [{"name": model, "context_length": context}] if outer.loaded else []
                    self._send(200, {"models": loaded})
                else:
                    self._send(200, {"models": [{"name": model}]})

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body["model"] != model:
                    self._send(404, {"error": "model not found"})
                    return
                outer.loaded = True
                self._send(200, {"done": True})

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def __enter__(self) -> "_Ollama":
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.shutdown()
        self.server.server_close()


def run_bridge(
    request: dict[str, object],
    *,
    result: dict[str, object] | None = None,
    environment: dict[str, str] | None = None,
    agent_attributes: dict[str, object] | None = None,
) -> tuple[int, dict[str, object], dict[str, object]]:
    captured: dict[str, object] = {}

    class FakeAIAgent:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)
            vars(self).update(agent_attributes or {})

        def run_conversation(self, **kwargs: object) -> dict[str, object]:
            captured["sent"] = kwargs["user_message"]
            return result or {"final_response": "ok", "messages": []}

    run_agent = types.ModuleType("run_agent")
    run_agent.AIAgent = FakeAIAgent  # type: ignore[attr-defined]
    package = types.ModuleType("hermes_cli")
    package.__path__ = []  # type: ignore[attr-defined]
    config = types.ModuleType("hermes_cli.config")
    config.load_config_readonly = lambda: {}  # type: ignore[attr-defined]
    spec = importlib.util.spec_from_file_location("jarvis_hermes_bridge_light_test", BRIDGE)
    assert spec is not None and spec.loader is not None
    bridge = importlib.util.module_from_spec(spec)
    stdout = io.StringIO()
    modules = {"run_agent": run_agent, "hermes_cli": package, "hermes_cli.config": config}
    with (
        patch.dict(sys.modules, modules),
        patch.dict("os.environ", {"JARVIS_HERMES_PROFILE": "", **(environment or {})}),
        patch("sys.stdin", io.StringIO(json.dumps(request))),
        patch("sys.stdout", stdout),
        patch("sys.stderr", io.StringIO()),
    ):
        spec.loader.exec_module(bridge)
        code = bridge.main()
    return code, captured, json.loads(stdout.getvalue())


def request_for(url: str, **values: object) -> dict[str, object]:
    return {"message": "Bonjour", "model": "qwen3.5:2b", "provider": "custom", "base_url": url, **values}


class LightProfileTests(unittest.TestCase):
    def test_small_served_context_uses_light_profile(self) -> None:
        with _Ollama(4096) as ollama:
            code, kwargs, response = run_bridge(request_for(ollama.url))
        self.assertEqual((code, response["final_response"]), (0, "ok"))
        self.assertEqual(kwargs["enabled_toolsets"], [])
        self.assertEqual(kwargs["reasoning_config"], {"enabled": False})
        self.assertEqual(kwargs["api_key"], "no-key-required")

    def test_sealed_request_opens_no_tool_and_stays_close_to_its_sources(self) -> None:
        with _Ollama(65_536) as ollama:
            _, kwargs, _ = run_bridge(request_for(ollama.url, sealed=True, toolsets=["terminal"]))
        self.assertEqual(kwargs["enabled_toolsets"], [])
        self.assertEqual(kwargs["request_overrides"]["temperature"], 0.2)
        _, kwargs, _ = run_bridge({"message": "bonjour", "base_url": "https://api.exemple.com/v1", "model": "m", "sealed": True})
        self.assertNotIn("request_overrides", kwargs)

    def test_large_served_context_keeps_tools(self) -> None:
        with _Ollama(65536) as ollama:
            _, kwargs, _ = run_bridge(request_for(ollama.url))
        self.assertEqual(kwargs["enabled_toolsets"], ["web"])

    def test_full_profile_can_be_forced(self) -> None:
        with _Ollama(4096) as ollama:
            _, kwargs, _ = run_bridge(
                request_for(ollama.url), environment={"JARVIS_HERMES_PROFILE": "full"}
            )
        self.assertEqual(kwargs["enabled_toolsets"], ["web"])

    def test_remote_provider_is_neither_probed_nor_given_a_placeholder_key(self) -> None:
        _, kwargs, _ = run_bridge(request_for("https://provider.example/v1"))
        self.assertEqual(kwargs["enabled_toolsets"], ["web"])
        self.assertNotIn("api_key", kwargs)

    def test_memories_are_shortened_but_not_the_user_message(self) -> None:
        question = "Quelle est la suite ?"
        memory = "souvenir " * 3000
        message = f"<jarvis_memory_context>\n{memory}\n</jarvis_memory_context>\n\n{question}"
        with _Ollama(4096) as ollama:
            _, kwargs, _ = run_bridge(request_for(ollama.url, message=message))
        sent = str(kwargs["sent"])
        self.assertLessEqual(len(sent), (4096 - 1600) * 3)
        self.assertTrue(sent.startswith("<jarvis_memory_context>\nsouvenir"))
        self.assertTrue(sent.endswith(f"</jarvis_memory_context>\n\n{question}"))

    def test_missing_model_and_stopped_server_are_distinguished(self) -> None:
        with _Ollama(4096) as ollama:
            code, _, response = run_bridge(request_for(ollama.url, model="absent:latest"))
        self.assertEqual((code, response), (1, {"failure": "model_missing"}))
        code, _, response = run_bridge(request_for(ollama.url))
        self.assertEqual((code, response), (1, {"failure": "unreachable"}))

    def test_hermes_error_text_is_not_an_answer(self) -> None:
        text = "Context length exceeded (10 tokens). Cannot compress further."
        code, _, response = run_bridge(
            {"message": "Bonjour"}, result={"final_response": text, "error": text, "failed": True}
        )
        self.assertEqual((code, response), (1, {"failure": "context"}))


class FailureMessageTests(unittest.TestCase):
    def _completed(self, stdout: str) -> CompletedProcess[str]:
        return CompletedProcess(args=["uv"], returncode=1, stdout=stdout, stderr="cle-privee")

    def test_known_code_becomes_a_readable_message(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").touch()
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            with patch("subprocess.run", return_value=self._completed('{"failure": "unreachable"}')):
                with self.assertRaisesRegex(HermesChatError, "ne répond pas"):
                    adapter.chat("Bonjour")
            with patch("subprocess.run", return_value=self._completed('{"failure": "cle-privee"}')):
                with self.assertRaisesRegex(RuntimeError, "Hermes a échoué") as raised:
                    adapter.chat("Bonjour")
        self.assertNotIn("cle-privee", str(raised.exception))

    def test_doctor_reports_the_failure(self) -> None:
        with (
            patch.object(HermesAdapter, "readiness", return_value={"ready": True}),
            patch.object(HermesAdapter, "chat", side_effect=HermesChatError("contexte trop petit")),
        ):
            ok, message = check_hermes(live=True, timeout=1)
        self.assertFalse(ok)
        self.assertIn("contexte trop petit", message)


class InMemoryInterfaceTests(unittest.TestCase):
    def test_a_running_server_keeps_serving_its_own_version(self) -> None:
        ui.preload()
        page, script = ui.content_bytes(), ui.static_asset("js/app.js")
        with patch.object(ui, "files", side_effect=AssertionError("lecture du disque")):
            self.assertEqual(ui.content_bytes(), page)
            self.assertEqual(ui.static_asset("js/app.js"), script)

    def test_form_never_reloads_the_page_without_its_script(self) -> None:
        page = ui.render()
        self.assertIn('id="request-form" class="composer" method="dialog"', page)
        self.assertIn('id="boot-error"', page)


if __name__ == "__main__":
    unittest.main()
