"""Tests for the guided model configuration command."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from jarvis.intelligence.config_cli import configure, main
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
                "n",
            ])
            result = configure(path, input_fn=lambda _prompt: next(answers))
            registry = load_model_registry(path)
        self.assertEqual(result, 0)
        model = registry.get("local-embedding-model")
        self.assertEqual(model.capabilities[0].value, "embeddings")
        self.assertNotIn("text_generation", [capability.value for capability in model.capabilities])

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
