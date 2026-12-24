from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class HermesBridgeConfigTests(unittest.TestCase):
    def _run_bridge(self, request: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
        captured: dict[str, object] = {}

        class FakeAIAgent:
            def __init__(self, **kwargs: object) -> None:
                captured.update(kwargs)

            def run_conversation(self, **kwargs: object) -> dict[str, object]:
                return {"final_response": "ok", "messages": []}

        run_agent = types.ModuleType("run_agent")
        run_agent.AIAgent = FakeAIAgent  # type: ignore[attr-defined]
        hermes_cli = types.ModuleType("hermes_cli")
        hermes_cli.__path__ = []  # type: ignore[attr-defined]
        hermes_auth = types.ModuleType("hermes_cli.auth")
        hermes_auth.PROVIDER_REGISTRY = {"openai-api": object(), "openai": object()}  # type: ignore[attr-defined]
        hermes_models = types.ModuleType("hermes_cli.models")
        hermes_models.normalize_provider = lambda provider: provider  # type: ignore[attr-defined]
        hermes_models.cached_provider_model_ids = (  # type: ignore[attr-defined]
            lambda provider, force_refresh=False: ["gpt-example", "bad" + chr(10) + "model", "gpt-example"]
        )
        hermes_config = types.ModuleType("hermes_cli.config")
        hermes_config.load_config_readonly = lambda: {  # type: ignore[attr-defined]
            "model": {
                "default": "global-model",
                "provider": "global-provider",
                "base_url": "https://global.example/v1",
                "api_mode": "anthropic_messages",
            }
        }
        bridge_path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "jarvis"
            / "runtime"
            / "hermes_bridge.py"
        )
        spec = importlib.util.spec_from_file_location("jarvis_hermes_bridge_test", bridge_path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Impossible de charger le pont Hermes pour le test.")
        bridge = importlib.util.module_from_spec(spec)
        stdin = io.StringIO(json.dumps(request))
        stdout = io.StringIO()
        with (
            patch.dict(sys.modules, {
                "run_agent": run_agent,
                "hermes_cli": hermes_cli,
                "hermes_cli.config": hermes_config,
                "hermes_cli.auth": hermes_auth,
                "hermes_cli.models": hermes_models,
            }),
            # These cases only cover configuration: no local model server is probed.
            patch.dict("os.environ", {"JARVIS_HERMES_PROFILE": "full"}),
            patch("sys.stdin", stdin),
            patch("sys.stdout", stdout),
            patch("sys.stderr", io.StringIO()),
        ):
            spec.loader.exec_module(bridge)
            self.assertEqual(bridge.main(), 0)
        return captured, json.loads(stdout.getvalue())

    def test_list_provider_models_returns_only_sanitized_catalog_data(self) -> None:
        kwargs, response = self._run_bridge({
            "action": "list_provider_models",
            "provider": "openai-api",
            "force_refresh": True,
        })
        self.assertEqual(kwargs, {})
        self.assertEqual(response["provider"], "openai-api")
        self.assertEqual(response["models"], ["gpt-example"])

    def test_model_specific_endpoint_does_not_inherit_global_api_mode(self) -> None:
        kwargs, response = self._run_bridge({
            "message": "Bonjour",
            "model": "qwen3:4b",
            "provider": "custom",
            "base_url": "http://127.0.0.1:11434/v1",
        })
        self.assertEqual(response["final_response"], "ok")
        self.assertEqual(kwargs["model"], "qwen3:4b")
        self.assertEqual(kwargs["provider"], "custom")
        self.assertEqual(kwargs["base_url"], "http://127.0.0.1:11434/v1")
        self.assertIsNone(kwargs["api_mode"])

    def test_legacy_request_preserves_global_provider_configuration(self) -> None:
        kwargs, _ = self._run_bridge({"message": "Bonjour"})
        self.assertEqual(kwargs["model"], "global-model")
        self.assertEqual(kwargs["provider"], "global-provider")
        self.assertEqual(kwargs["base_url"], "https://global.example/v1")
        self.assertEqual(kwargs["api_mode"], "anthropic_messages")

    def test_provider_override_does_not_inherit_global_base_url(self) -> None:
        kwargs, response = self._run_bridge({
            "message": "Bonjour",
            "model": "gpt-example",
            "provider": "openai-api",
        })
        self.assertEqual(response["final_response"], "ok")
        self.assertEqual(kwargs["provider"], "openai-api")
        self.assertIsNone(kwargs["base_url"])
        self.assertIsNone(kwargs["api_mode"])

    def test_same_provider_override_preserves_global_endpoint(self) -> None:
        kwargs, _ = self._run_bridge({
            "message": "Bonjour",
            "provider": "global-provider",
        })
        self.assertEqual(kwargs["provider"], "global-provider")
        self.assertEqual(kwargs["base_url"], "https://global.example/v1")
        self.assertEqual(kwargs["api_mode"], "anthropic_messages")

    def test_explicit_model_transport_overrides_global_transport(self) -> None:
        kwargs, _ = self._run_bridge({
            "message": "Bonjour",
            "provider": "custom",
            "base_url": "http://127.0.0.1:11434/v1",
            "api_mode": "chat_completions",
        })
        self.assertEqual(kwargs["api_mode"], "chat_completions")


if __name__ == "__main__":
    unittest.main()
