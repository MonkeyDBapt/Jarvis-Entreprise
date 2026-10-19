import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.doctor import check_data_directory, check_hermes, check_model_registry, check_package


class DoctorTests(unittest.TestCase):
    def test_package_check(self):
        ok, message = check_package()
        self.assertTrue(ok, message)

    def test_data_directory_check(self):
        ok, message = check_data_directory()
        self.assertTrue(ok, message)

    def test_missing_model_registry_is_informational(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "models.json"
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(missing)}):
                ok, message = check_model_registry()
        self.assertTrue(ok, message)
        self.assertIn("automatic selection disabled", message)

    def test_invalid_model_registry_fails_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "models.json"
            config.write_text("{invalid", encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(config)}):
                ok, message = check_model_registry()
        self.assertFalse(ok)
        self.assertIn("model registry invalid", message)

    def test_hermes_non_live_check_does_not_call_provider(self):
        with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
            adapter_cls.return_value.readiness.return_value = {
                "ready": True,
                "reason": "ready",
            }
            ok, message = check_hermes(live=False, timeout=1)
        self.assertTrue(ok, message)
        adapter_cls.return_value.chat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
