"""Tests for the local model registry configuration boundary."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.intelligence import ModelCapability, ModelType, load_model_registry, model_usage_for_selection


class ModelConfigTests(unittest.TestCase):
    def test_missing_config_returns_empty_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry = load_model_registry(Path(directory) / "missing.json")
        self.assertEqual(len(registry), 0)

    def test_loads_declared_models_and_capabilities(self) -> None:
        document = {
            "version": 1,
            "models": [
                {
                    "id": "local-general",
                    "name": "Local general",
                    "provider": "local",
                    "model_id": "provider-model-name",
                    "model_type": "llm",
                    "capabilities": ["text_generation"],
                    "description": "Example local model",
                },
                {
                    "id": "local-reasoner",
                    "name": "Local reasoner",
                    "provider": "local",
                    "model_id": "provider-reasoner-name",
                    "model_type": "reasoning",
                    "capabilities": ["text_generation", "reasoning"],
                },
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            registry = load_model_registry(path)

        self.assertEqual(len(registry), 2)
        self.assertEqual(registry.get("local-reasoner").model_type, ModelType.REASONING)
        self.assertTrue(registry.get("local-reasoner").supports(ModelCapability.REASONING))

    def test_unknown_fields_are_rejected_instead_of_ignored(self) -> None:
        document = {
            "models": [{
                "id": "local-general",
                "name": "Local general",
                "provider": "local",
                "model_id": "model",
                "capabilites": ["text_generation"],
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Clés inconnues"):
                load_model_registry(path)

    def test_placeholder_model_id_is_rejected(self) -> None:
        document = {
            "models": [{
                "id": "local-general",
                "name": "Local general",
                "provider": "local",
                "model_id": "REMPLACER_PAR_IDENTIFIANT_HERMES",
                "capabilities": ["text_generation"],
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "identifiant d'exemple"):
                load_model_registry(path)

    def test_selection_rejects_unknown_and_non_text_models(self) -> None:
        document = {
            "models": [{
                "id": "embedder",
                "name": "Embedder",
                "provider": "local",
                "model_id": "embedding-model",
                "model_type": "embedding",
                "capabilities": ["embeddings"],
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "n'est pas déclaré"):
                model_usage_for_selection("missing", path)
            with self.assertRaisesRegex(ValueError, "génération de texte"):
                model_usage_for_selection("embedder", path)

    def test_explicit_selection_builds_a_constrained_usage_request(self) -> None:
        document = {
            "models": [{
                "id": "local-reasoner",
                "name": "Local reasoner",
                "provider": "local",
                "model_id": "reasoner-v1",
                "model_type": "reasoning",
                "capabilities": ["text_generation", "reasoning"],
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            usage = model_usage_for_selection("local-reasoner", path)
        self.assertEqual(usage.model_id, "local-reasoner")
        self.assertIs(usage.model_type, ModelType.REASONING)
        self.assertEqual(usage.required_capabilities, (ModelCapability.TEXT_GENERATION,))


    def test_inline_credentials_are_rejected_from_model_configuration(self) -> None:
        document = {
            "version": 1,
            "models": [{
                "id": "local-general",
                "name": "Local general",
                "provider": "local",
                "model_id": "model",
                "capabilities": ["text_generation"],
                "configuration": {
                    "provider_configuration": {
                        "nested": {"api_key": "must-not-be-stored"}
                    }
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "secret intégré"):
                load_model_registry(path)

    def test_named_secret_references_remain_allowed(self) -> None:
        document = {
            "version": 1,
            "models": [{
                "id": "remote-general",
                "name": "Remote general",
                "provider": "remote",
                "model_id": "model",
                "capabilities": ["text_generation"],
                "configuration": {
                    "secret_refs": {"api_key": "env:JARVIS_PROVIDER_API_KEY"}
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            registry = load_model_registry(path)
        self.assertEqual(len(registry), 1)


    def test_raw_secret_value_is_rejected_even_under_secret_refs(self) -> None:
        document = {
            "version": 1,
            "models": [{
                "id": "remote-general",
                "name": "Remote general",
                "provider": "remote",
                "model_id": "model",
                "capabilities": ["text_generation"],
                "configuration": {
                    "secret_refs": {"api_key": "sk-example-raw-secret"}
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "env:NOM_VARIABLE"):
                load_model_registry(path)

    def test_keyring_and_secret_store_references_are_allowed(self) -> None:
        document = {
            "version": 1,
            "models": [{
                "id": "remote-general",
                "name": "Remote general",
                "provider": "remote",
                "model_id": "model",
                "capabilities": ["text_generation"],
                "configuration": {
                    "secret_refs": {
                        "api_key": "env:JARVIS_PROVIDER_API_KEY",
                        "token": "keyring:jarvis/provider",
                        "secondary": "secret://vault/jarvis/provider",
                    }
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            registry = load_model_registry(path)
        self.assertEqual(len(registry), 1)


if __name__ == "__main__":
    unittest.main()
