from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.runtime.hermes_adapter import HermesAdapter


class HermesProviderCatalogAdapterTests(unittest.TestCase):
    def test_list_provider_models_sends_explicit_request_and_parses_response(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(
                returncode=0,
                stdout='{"provider":"openai","models":["gpt-example","gpt-other"]}',
                stderr="",
            )
            with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed) as run:
                provider, models = adapter.list_provider_models(
                    "openai-api", force_refresh=True, timeout=12.0
                )

        self.assertEqual(provider, "openai")
        self.assertEqual(models, ["gpt-example", "gpt-other"])
        request = json.loads(run.call_args.kwargs["input"])
        self.assertEqual(request, {
            "action": "list_provider_models",
            "provider": "openai-api",
            "force_refresh": True,
        })
        self.assertEqual(run.call_args.kwargs["timeout"], 12.0)

    def test_list_provider_models_does_not_relay_stderr_that_may_contain_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            hermes_dir = Path(directory)
            (hermes_dir / "run_agent.py").write_text("# test runtime", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=hermes_dir, uv_executable="uv")
            completed = SimpleNamespace(returncode=1, stdout="", stderr="api_key=do-not-print")
            with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed):
                with self.assertRaises(RuntimeError) as raised:
                    adapter.list_provider_models("openai")
        self.assertNotIn("do-not-print", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
