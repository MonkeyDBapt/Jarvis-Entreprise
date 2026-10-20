"""Tests for the guided model configuration command."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.intelligence.config_cli import (
    MAX_REMOTE_MODEL_CATALOG_BYTES,
    configure,
    discover_hermes_provider,
    discover_ollama,
    discover_openai_compatible,
    main,
)
from jarvis.intelligence import load_model_registry


class ModelConfigCliTests(unittest.TestCase):
    def test_configure_creates_a_valid_registry_without_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            answers = iter([
                "Qwen local",
                "local",
                "qwen3:4b",
                "",
                "1",
                "1,2",
                "",
                "",
                "",
                "n",
            ])
            result = configure(path, input_fn=lambda _prompt: next(answers))
            registry = load_model_registry(path)
            written_config = path.read_text(encoding="utf-8")

        self.assertEqual(result, 0)
        self.assertEqual(len(registry), 1)
        model = registry.get("local-qwen-local")
        self.assertEqual(model.model_id, "qwen3:4b")
        self.assertEqual(
            {capability.value for capability in model.capabilities},
            {"text_generation", "reasoning"},
        )
        self.assertNotIn("api_key", written_config)

    def test_configure_allows_embedding_model_without_text_generation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            answers = iter([
                "Embedding model",
                "local",
                "embedding-v1",
                "",
                "3",
                "7",
                "",
                "",
                "",
                "n",
            ])
            result = configure(path, input_fn=lambda _prompt: next(answers))
            registry = load_model_registry(path)
        self.assertEqual(result, 0)
        model = registry.get("local-embedding-model")
        self.assertEqual(model.capabilities[0].value, "embeddings")
        self.assertNotIn("text_generation", [capability.value for capability in model.capabilities])

    def test_configure_writes_optional_provider_overrides_without_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            answers = iter([
                "Local endpoint",
                "custom",
                "qwen3:4b",
                "",
                "1",
                "1",
                "openai-api",
                "http://127.0.0.1:1234/v1",
                "chat_completions",
                "n",
            ])
            result = configure(path, input_fn=lambda _prompt: next(answers))
            registry = load_model_registry(path)
        self.assertEqual(result, 0)
        configuration = registry.get("local-local-endpoint").configuration
        self.assertEqual(configuration.provider_configuration["hermes_provider"], "openai-api")
        self.assertEqual(configuration.provider_configuration["base_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(configuration.provider_configuration["api_mode"], "chat_completions")

    def test_discover_hermes_provider_imports_only_confirmed_models(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            with patch("jarvis.runtime.HermesAdapter") as adapter_class:
                adapter_class.return_value.list_provider_models.return_value = (
                    "openai-api",
                    ["gpt-example", "gpt-rejected"],
                )
                answers = iter(["y", "n"])
                result = discover_hermes_provider(
                    path,
                    "openai-api",
                    input_fn=lambda _prompt: next(answers),
                )
            registry = load_model_registry(path)

        self.assertEqual(result, 0)
        self.assertEqual(len(registry), 1)
        model = registry.get("hermes-openai-api-gpt-example")
        self.assertEqual(model.model_id, "gpt-example")
        self.assertEqual(model.configuration.provider_configuration["hermes_provider"], "openai-api")
        adapter_class.return_value.list_provider_models.assert_called_once_with(
            "openai-api", force_refresh=False, timeout=20.0
        )

    def test_discover_hermes_provider_rejects_invalid_provider_without_runtime_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch("jarvis.runtime.HermesAdapter") as adapter_class:
                result = discover_hermes_provider(Path(directory) / "models.json", "bad provider")
        self.assertEqual(result, 1)
        adapter_class.assert_not_called()

    def test_discover_ollama_adds_models_with_local_endpoint_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({
                "models": [
                    {"name": "qwen3:4b"},
                    {"name": "llama3.2:latest"},
                ]
            }).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response) as opener:
                result = discover_ollama(path, endpoint="http://127.0.0.1:11434")
            registry = load_model_registry(path)

        self.assertEqual(result, 0)
        self.assertEqual(len(registry), 2)
        model = registry.get("ollama-qwen3-4b")
        self.assertEqual(model.model_id, "qwen3:4b")
        self.assertEqual({cap.value for cap in model.capabilities}, {"text_generation"})
        self.assertEqual(model.configuration.provider_configuration["hermes_provider"], "custom")
        self.assertEqual(
            model.configuration.provider_configuration["base_url"],
            "http://127.0.0.1:11434/v1",
        )
        self.assertEqual(
            model.configuration.provider_configuration["api_mode"],
            "chat_completions",
        )
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/tags")
        self.assertEqual(opener.call_args.kwargs["timeout"], 3.0)

    def test_discover_ollama_rejects_oversized_catalog_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(b"x" * (MAX_REMOTE_MODEL_CATALOG_BYTES + 1))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_ollama(path)
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_ollama_rejects_catalogs_over_500_models(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({
                "models": [{"name": f"model-{index}"} for index in range(501)]
            }).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_ollama(path)
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_ollama_skips_model_names_with_control_characters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({
                "models": [{"name": "safe-model"}, {"name": "bad\nmodel"}]
            }).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_ollama(path)
            registry = load_model_registry(path)
        self.assertEqual(result, 0)
        self.assertEqual(len(registry), 1)
        self.assertEqual(registry.get("ollama-safe-model").model_id, "safe-model")

    def test_discover_ollama_preserves_existing_models_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps({
                "version": 1,
                "models": [{
                    "id": "manual-model",
                    "name": "Manual model",
                    "provider": "custom",
                    "model_id": "manual-v1",
                    "capabilities": ["text_generation"],
                }],
            }), encoding="utf-8")
            payload = {"models": [{"name": "qwen3:4b"}]}
            with patch(
                "jarvis.intelligence.config_cli.urlopen",
                side_effect=[io.BytesIO(json.dumps(payload).encode()), io.BytesIO(json.dumps(payload).encode())],
            ):
                self.assertEqual(discover_ollama(path), 0)
                self.assertEqual(discover_ollama(path), 0)
            registry = load_model_registry(path)

        self.assertEqual(len(registry), 2)
        self.assertEqual(registry.get("manual-model").model_id, "manual-v1")

    def test_discover_ollama_rejects_unsafe_or_malformed_endpoints_without_network_access(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            with patch("jarvis.intelligence.config_cli.urlopen") as opener:
                for endpoint in (
                    "http://user:password@127.0.0.1:11434",
                    "http://127.0.0.1:99999",
                    "http://127.0.0.1:11434/v1",
                ):
                    self.assertEqual(discover_ollama(path, endpoint=endpoint), 1)
        self.assertFalse(path.exists())
        opener.assert_not_called()

    def test_discover_ollama_rejects_invalid_payload_without_creating_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({"unexpected": []}).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_ollama(path)
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_ollama_preserves_invalid_existing_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            original = '{"version": 1, "models": "not-a-list"}'
            path.write_text(original, encoding="utf-8")
            response = io.BytesIO(json.dumps({"models": [{"name": "qwen3:4b"}]}).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response) as opener:
                result = discover_ollama(path)
            self.assertEqual(result, 1)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            opener.assert_not_called()

    def test_discover_openai_compatible_requires_confirmation_and_never_saves_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({
                "data": [
                    {"id": "qwen3:4b"},
                    {"id": "text-embedding-3-small"},
                ]
            }).encode("utf-8"))
            answers = iter(["yes", "no"])
            with patch.dict("os.environ", {"JARVIS_TEST_DISCOVERY_KEY": "do-not-save-this"}):
                with patch("jarvis.intelligence.config_cli.urlopen", return_value=response) as opener:
                    result = discover_openai_compatible(
                        path,
                        "http://127.0.0.1:1234/v1",
                        provider_label="LM Studio",
                        api_key_env="JARVIS_TEST_DISCOVERY_KEY",
                        input_fn=lambda _prompt: next(answers),
                    )
            registry = load_model_registry(path)
            written = path.read_text(encoding="utf-8")

        self.assertEqual(result, 0)
        self.assertEqual(len(registry), 1)
        model = registry.get("remote-lm-studio-qwen3-4b")
        self.assertEqual(model.model_id, "qwen3:4b")
        self.assertEqual(model.provider, "LM Studio")
        self.assertEqual(model.configuration.provider_configuration["base_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(model.configuration.provider_configuration["hermes_provider"], "openai-api")
        self.assertNotIn("do-not-save-this", written)
        self.assertNotIn("JARVIS_TEST_DISCOVERY_KEY", written)
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:1234/v1/models")
        self.assertEqual(request.get_header("Authorization"), "Bearer do-not-save-this")

    def test_discover_openai_compatible_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            payload = {"data": [{"id": "qwen3:4b"}]}
            with patch("jarvis.intelligence.config_cli.urlopen", side_effect=[
                io.BytesIO(json.dumps(payload).encode()),
                io.BytesIO(json.dumps(payload).encode()),
            ]):
                first = discover_openai_compatible(
                    path,
                    "http://127.0.0.1:1234/v1",
                    provider_label="LM Studio",
                    input_fn=lambda _prompt: "yes",
                )
                second = discover_openai_compatible(
                    path,
                    "http://127.0.0.1:1234/v1",
                    provider_label="LM Studio",
                    input_fn=lambda _prompt: self.fail("Existing models must not be prompted again"),
                )
            registry = load_model_registry(path)

        self.assertEqual((first, second), (0, 0))
        self.assertEqual(len(registry), 1)

    def test_discover_openai_compatible_caps_number_of_catalog_entries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({
                "data": [{"id": f"model-{index}"} for index in range(501)]
            }).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_openai_compatible(path, "http://127.0.0.1:1234/v1")
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_openai_compatible_caps_catalog_response_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(b" " * (2 * 1024 * 1024 + 1))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_openai_compatible(path, "http://127.0.0.1:1234/v1")
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_openai_compatible_rejects_invalid_catalog_without_creating_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            response = io.BytesIO(json.dumps({"unexpected": []}).encode("utf-8"))
            with patch("jarvis.intelligence.config_cli.urlopen", return_value=response):
                result = discover_openai_compatible(path, "http://127.0.0.1:1234/v1")
        self.assertEqual(result, 1)
        self.assertFalse(path.exists())

    def test_discover_openai_compatible_rejects_credentials_and_missing_key_without_network(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            with patch("jarvis.intelligence.config_cli.urlopen") as opener:
                self.assertEqual(
                    discover_openai_compatible(path, "http://user:pass@127.0.0.1:1234/v1"),
                    1,
                )
                self.assertEqual(discover_openai_compatible(path, "http://bad host:1234/v1"), 1)
                with patch.dict("os.environ", {"BAD_DISCOVERY_KEY": "bad\nkey"}):
                    self.assertEqual(
                        discover_openai_compatible(
                            path,
                            "https://api.example.test/v1",
                            api_key_env="BAD_DISCOVERY_KEY",
                        ),
                        1,
                    )
                with patch.dict("os.environ", {}, clear=True):
                    self.assertEqual(
                        discover_openai_compatible(
                            path,
                            "https://api.example.test/v1",
                            api_key_env="MISSING_DISCOVERY_KEY",
                        ),
                        1,
                    )
        self.assertFalse(path.exists())
        opener.assert_not_called()

    def test_configure_refuses_placeholder_model_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            answers = iter(["Example", "local", "REMPLACER_PAR_IDENTIFIANT_HERMES"])
            result = configure(path, input_fn=lambda _prompt: next(answers))
            self.assertEqual(result, 1)
            self.assertFalse(path.exists())

    def test_list_and_validate_commands_work_without_a_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--path", str(path), "validate"]), 0)
            self.assertIn("Aucun modèle déclaré", output.getvalue())
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["--path", str(path), "list"]), 0)
            self.assertIn("jarvis-models configure", output.getvalue())


if __name__ == "__main__":
    unittest.main()
