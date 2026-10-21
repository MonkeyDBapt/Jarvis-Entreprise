from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from jarvis.runtime.hermes_adapter import HermesAdapter


class HermesAdapterErrorTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
