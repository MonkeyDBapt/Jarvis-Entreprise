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


if __name__ == "__main__":
    unittest.main()
