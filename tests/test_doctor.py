import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from jarvis.doctor import check_data_directory, check_hermes, check_model_registry, check_package, main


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

    def test_live_probe_can_target_a_registered_model_without_exposing_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "models.json"
            config.write_text(json.dumps({
                "version": 1,
                "models": [{
                    "id": "local-qwen",
                    "name": "Local Qwen",
                    "provider": "local",
                    "model_id": "qwen3:4b",
                    "capabilities": ["text_generation"],
                    "configuration": {
                        "provider_configuration": {
                            "hermes_provider": "custom",
                            "base_url": "http://127.0.0.1:1234/v1",
                            "api_mode": "chat_completions",
                        },
                        "secret_refs": {"api_key": "env:LOCAL_MODEL_SECRET"},
                    },
                }],
            }), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(config)}):
                with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
                    adapter_cls.return_value.readiness.return_value = {"ready": True, "reason": "ready"}
                    adapter_cls.return_value.chat.return_value = "OK"
                    ok, message = check_hermes(
                        live=True,
                        timeout=7,
                        model_selection_id="local-qwen",
                    )

        self.assertTrue(ok, message)
        self.assertIn("local-qwen", message)
        self.assertIn("qwen3:4b", message)
        self.assertNotIn("127.0.0.1:1234", message)
        self.assertNotIn("LOCAL_MODEL_SECRET", message)
        kwargs = adapter_cls.return_value.chat.call_args.kwargs
        self.assertEqual(kwargs["model"], "qwen3:4b")
        self.assertEqual(kwargs["provider"], "custom")
        self.assertEqual(kwargs["base_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(kwargs["api_mode"], "chat_completions")
        self.assertEqual(kwargs["timeout"], 7)

    def test_live_probe_suppresses_raw_provider_errors_that_may_contain_secrets(self):
        with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
            adapter_cls.return_value.readiness.return_value = {"ready": True, "reason": "ready"}
            adapter_cls.return_value.chat.side_effect = RuntimeError("api_key=super-secret-value")
            ok, message = check_hermes(live=True, timeout=1)

        self.assertFalse(ok)
        self.assertIn("RuntimeError", message)
        self.assertIn("inspect local Hermes logs", message)
        self.assertNotIn("super-secret-value", message)

    def test_live_probe_requires_model_to_be_declared_for_text_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "models.json"
            config.write_text(json.dumps({
                "version": 1,
                "models": [{
                    "id": "embedding",
                    "name": "Embedding",
                    "provider": "local",
                    "model_id": "embedding-v1",
                    "model_type": "embedding",
                    "capabilities": ["embeddings"],
                }],
            }), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(config)}):
                with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
                    adapter_cls.return_value.readiness.return_value = {"ready": True, "reason": "ready"}
                    ok, message = check_hermes(
                        live=True,
                        timeout=1,
                        model_selection_id="embedding",
                    )
        self.assertFalse(ok)
        self.assertIn("not declared for text generation", message)
        adapter_cls.return_value.chat.assert_not_called()

    def test_hermes_non_live_check_does_not_call_provider(self):
        with patch("jarvis.doctor.HermesAdapter") as adapter_cls:
            adapter_cls.return_value.readiness.return_value = {
                "ready": True,
                "reason": "ready",
            }
            ok, message = check_hermes(live=False, timeout=1)
        self.assertTrue(ok, message)
        adapter_cls.return_value.chat.assert_not_called()


    def test_non_live_diagnostic_does_not_claim_provider_is_operational(self):
        output = StringIO()
        with patch("jarvis.doctor.check_package", return_value=(True, "package imports OK")), \
             patch("jarvis.doctor.check_data_directory", return_value=(True, "data directory writable")), \
             patch("jarvis.doctor.check_model_registry", return_value=(True, "no model registry")), \
             patch("jarvis.doctor.check_hermes", return_value=(True, "Hermes runtime installed (provider not probed)")):
            with redirect_stdout(output):
                result = main([])

        self.assertEqual(result, 0)
        self.assertIn("JARVIS local readiness: READY", output.getvalue())
        self.assertIn("provider not probed", output.getvalue())
        self.assertNotIn("JARVIS readiness: READY", output.getvalue())

    def test_live_diagnostic_marks_provider_probe_as_passed(self):
        output = StringIO()
        with patch("jarvis.doctor.check_package", return_value=(True, "package imports OK")), \
             patch("jarvis.doctor.check_data_directory", return_value=(True, "data directory writable")), \
             patch("jarvis.doctor.check_model_registry", return_value=(True, "registry OK")), \
             patch("jarvis.doctor.check_hermes", return_value=(True, "live provider probe succeeded")):
            with redirect_stdout(output):
                result = main(["--live"])

        self.assertEqual(result, 0)
        self.assertIn("JARVIS readiness: READY (live provider probe passed)", output.getvalue())


if __name__ == "__main__":
    unittest.main()
