from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.runtime.hermes_adapter import HermesAdapter


class HermesAdapterProviderOverrideTests(unittest.TestCase):
    def test_provider_overrides_are_sent_only_when_explicitly_configured(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=0, stdout='{"final_response":"ok"}', stderr="")
            with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                response = adapter.chat(
                    "Bonjour",
                    model="qwen-local",
                    provider="openai-api",
                    base_url="http://127.0.0.1:1234/v1",
                    api_mode="openai",
                )

        self.assertEqual(response, "ok")
        request = json.loads(run.call_args.kwargs["input"])
        self.assertEqual(request["provider"], "openai-api")
        self.assertEqual(request["base_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(request["api_mode"], "openai")

    def test_legacy_requests_omit_provider_override_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=0, stdout='{"final_response":"ok"}', stderr="")
            with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                adapter.chat("Bonjour", model="existing-model")

        request = json.loads(run.call_args.kwargs["input"])
        self.assertNotIn("provider", request)
        self.assertNotIn("base_url", request)
        self.assertNotIn("api_mode", request)


    def test_chat_uses_bounded_default_timeout_when_not_configured(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=0, stdout='{"final_response":"ok"}', stderr="")
            with patch.dict("os.environ", {}, clear=False) as environment:
                environment.pop("JARVIS_HERMES_TIMEOUT_SECONDS", None)
                with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                    adapter.chat("Bonjour")

        self.assertEqual(run.call_args.kwargs["timeout"], 300.0)

    def test_chat_uses_configured_timeout_when_not_explicitly_overridden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=0, stdout='{"final_response":"ok"}', stderr="")
            with patch.dict("os.environ", {"JARVIS_HERMES_TIMEOUT_SECONDS": "45"}):
                with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                    adapter.chat("Bonjour")

        self.assertEqual(run.call_args.kwargs["timeout"], 45.0)

    def test_explicit_chat_timeout_overrides_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=0, stdout='{"final_response":"ok"}', stderr="")
            with patch.dict("os.environ", {"JARVIS_HERMES_TIMEOUT_SECONDS": "45"}):
                with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                    adapter.chat("Bonjour", timeout=12)

        self.assertEqual(run.call_args.kwargs["timeout"], 12)

    def test_invalid_configured_timeout_fails_before_runtime_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            with patch.dict("os.environ", {"JARVIS_HERMES_TIMEOUT_SECONDS": "0"}):
                with patch("jarvis.runtime.hermes_adapter.subprocess.run") as run:
                    with self.assertRaisesRegex(ValueError, "JARVIS_HERMES_TIMEOUT_SECONDS"):
                        adapter.chat("Bonjour")
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
