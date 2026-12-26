from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from jarvis.runtime import system_status


class _Ollama(BaseHTTPRequestHandler):
    calls: list[str] = []
    answers = {
        "/api/tags": {"models": [{"name": "qwen3.5:2b", "size": 2_700_000_000}, {"name": "autre:4b", "size": 3}, {"x": 1}]},
        "/api/ps": {"models": [{"name": "qwen3.5:2b", "size": 2_900_000_000, "context_length": 4096}]},
    }

    def do_GET(self) -> None:
        self.calls.append(self.path)
        body = json.dumps(self.answers.get(self.path, {})).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


class SystemStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        system_status._cache.clear()
        _Ollama.calls = []
        self.server = HTTPServer(("127.0.0.1", 0), _Ollama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.root = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        system_status._cache.clear()

    def test_loaded_and_idle_models_are_told_apart_without_loading_any(self) -> None:
        status = system_status.ollama_status([self.root + "/v1"])
        self.assertTrue(status["reachable"])
        loaded, idle = status["models"]
        self.assertEqual((loaded["loaded"], loaded["memory"], loaded["context"]), (True, 2_900_000_000, 4096))
        self.assertEqual((idle["name"], idle["loaded"], idle["memory"]), ("autre:4b", False, None))
        self.assertEqual(set(_Ollama.calls), {"/api/tags", "/api/ps"})

    def test_repeated_reads_ask_ollama_once(self) -> None:
        for _ in range(3):
            system_status.ollama_status([self.root])
        self.assertEqual(len(_Ollama.calls), 2)

    def test_missing_or_foreign_server_is_reported_as_unreachable(self) -> None:
        with patch.dict(_Ollama.answers, {"/api/ps": {}}):
            self.assertEqual(system_status.ollama_status([self.root]), {"reachable": False, "models": []})
        self.assertEqual(system_status.ollama_status(["http://127.0.0.1:1"]), {"reachable": False, "models": []})

    def test_default_address_and_duplicates(self) -> None:
        self.assertEqual(system_status.ollama_roots([]), (system_status.DEFAULT_OLLAMA_URL,))
        self.assertEqual(
            system_status.ollama_roots(["http://localhost:11434/v1", "http://localhost:11434", "file:///etc"]),
            ("http://localhost:11434",),
        )

    def test_memory_is_measured_or_absent(self) -> None:
        memory = system_status.memory_usage()
        if memory is not None:
            self.assertGreater(memory["total"], memory["used"])
        with patch.object(system_status, "_linux_memory", side_effect=OSError), patch.object(
            system_status, "_windows_memory", side_effect=OSError
        ):
            self.assertIsNone(system_status.memory_usage())

    def test_hermes_version_is_read_from_its_project_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(system_status.hermes_version(Path(folder)))
            Path(folder, "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1.1.1"\n', encoding="utf-8")
            self.assertEqual(system_status.hermes_version(Path(folder)), "1.1.1")


if __name__ == "__main__":
    unittest.main()
