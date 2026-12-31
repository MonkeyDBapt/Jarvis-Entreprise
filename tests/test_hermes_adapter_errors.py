from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

from jarvis.runtime.hermes_adapter import HermesAdapter


class HermesAdapterErrorTests(unittest.TestCase):
    def test_explicit_chat_timeout_cannot_exceed_one_hour(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").write_text("# test runtime placeholder\\n", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            with self.assertRaisesRegex(ValueError, "3600"):
                adapter.chat("x", timeout=3601)

    def test_chat_does_not_expose_raw_provider_output_on_failure(self):
        secret = "api_key=super-secret-value"
        private_endpoint = "https://private.example.invalid/tenant/123"
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").write_text("# test runtime placeholder\n", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            completed = CompletedProcess(
                args=["uv", "run", "python", "hermes_bridge.py"],
                returncode=1,
                stdout=f"provider failed: {secret}",
                stderr=f"request failed at {private_endpoint}; {secret}",
            )
            with patch("jarvis.runtime.hermes_adapter.subprocess.run", return_value=completed):
                with self.assertRaisesRegex(RuntimeError, "Hermes a échoué") as raised:
                    adapter.chat("Test request")

        message = str(raised.exception)
        self.assertIn("(1)", message)
        self.assertIn("journaux locaux Hermes", message)
        self.assertNotIn(secret, message)
        self.assertNotIn(private_endpoint, message)

    def test_chat_uses_utf8_for_windows_bridge_pipes_and_preserves_multiline_text(self):
        message = "Prépare une présentation\n\nDeuxième ligne"
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").write_text("# test runtime placeholder\n", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            response = '{"final_response":"Présentation\\n\\nDeuxième ligne"}'
            with patch(
                "jarvis.runtime.hermes_adapter.subprocess.run",
                return_value=CompletedProcess(args=["uv"], returncode=0, stdout=response, stderr=""),
            ) as run:
                result = adapter.chat(message)

        self.assertEqual(result, "Présentation\n\nDeuxième ligne")
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(run.call_args.kwargs["errors"], "strict")
        self.assertEqual(run.call_args.kwargs["env"]["PYTHONUTF8"], "1")
        self.assertEqual(run.call_args.kwargs["env"]["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["message"], message)

    def test_provider_catalog_uses_utf8_for_windows_bridge_pipes(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").write_text("# test runtime placeholder\n", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            response = '{"provider":"openai-api","models":["modèle-é"]}'
            with patch(
                "jarvis.runtime.hermes_adapter.subprocess.run",
                return_value=CompletedProcess(args=["uv"], returncode=0, stdout=response, stderr=""),
            ) as run:
                provider, models = adapter.list_provider_models("openai-api")

        self.assertEqual(provider, "openai-api")
        self.assertEqual(models, ["modèle-é"])
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(run.call_args.kwargs["env"]["PYTHONIOENCODING"], "utf-8")


    def test_chat_reports_a_sanitized_timeout_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").write_text("# test runtime placeholder\\n", encoding="utf-8")
            adapter = HermesAdapter(hermes_dir=directory, uv_executable="uv")
            with patch(
                "jarvis.runtime.hermes_adapter.subprocess.run",
                side_effect=TimeoutExpired(cmd=["uv", "run"], timeout=300),
            ):
                with self.assertRaisesRegex(TimeoutError, "après 300 secondes") as raised:
                    adapter.chat("Private prompt content")

        self.assertIn("journaux Hermes locaux", str(raised.exception))
        self.assertNotIn("Private prompt content", str(raised.exception))
        self.assertNotIn("uv", str(raised.exception))

if __name__ == "__main__":
    unittest.main()
