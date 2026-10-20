from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core import (
    load_custom_agent_definitions, load_custom_agent_manifest, save_custom_agent_manifest,
)
from jarvis.core.custom_agent_registry import MAX_FILE_BYTES


class CustomAgentRegistryTests(unittest.TestCase):
    def test_missing_manifest_is_empty_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            self.assertEqual(load_custom_agent_definitions(path), [])
            self.assertFalse(path.exists())

    def test_loads_model_backed_agent_without_arbitrary_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            path.write_text(json.dumps({
                "version": 1,
                "agents": [{
                    "id": "custom/researcher",
                    "name": "Researcher",
                    "role": "research assistant",
                    "description": "Summarize provided sources and identify uncertainty.",
                    "capabilities": ["research.summarize", "analysis"],
                    "model": "qwen3:4b",
                }],
            }), encoding="utf-8")
            agents = load_custom_agent_definitions(path)

        self.assertEqual(len(agents), 1)
        agent = agents[0]
        self.assertEqual(agent.id, "custom/researcher")
        self.assertEqual(agent.role, "research assistant")
        self.assertEqual(agent.capabilities, ["research.summarize", "analysis"])
        self.assertEqual(agent.configuration, {"model": "qwen3:4b"})

    def test_disabled_agents_are_validated_but_not_loadable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            path.write_text(json.dumps({
                "version": 1,
                "agents": [{
                    "id": "custom/disabled",
                    "name": "Disabled",
                    "enabled": False,
                }],
            }), encoding="utf-8")
            self.assertEqual(load_custom_agent_definitions(path), [])

    def test_rejects_unknown_fields_duplicate_ids_and_unsafe_ids(self) -> None:
        cases = [
            [{"id": "custom/x", "name": "Agent", "command": "whoami"}],
            [
                {"id": "custom/same", "name": "One"},
                {"id": "custom/same", "name": "Two"},
            ],
            [{"id": "custom/../escape", "name": "Escape"}],
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entries in enumerate(cases):
                path = Path(directory) / f"invalid-{index}.json"
                path.write_text(json.dumps({"version": 1, "agents": entries}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_agent_definitions(path)

    def test_rejects_url_secret_pattern_and_control_characters(self) -> None:
        cases = [
            {"id": "custom/x", "name": "Agent", "description": "use https://example.com"},
            {"id": "custom/x", "name": "Agent", "role": "password: exposed"},
            {"id": "custom/x", "name": "Agent\nInjected"},
            {"id": "custom/x", "name": "Agent", "model": "http://127.0.0.1:11434"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entry in enumerate(cases):
                path = Path(directory) / f"invalid-{index}.json"
                path.write_text(json.dumps({"version": 1, "agents": [entry]}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_agent_definitions(path)

    def test_rejects_oversized_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            path.write_bytes(b" " * (1_048_577))
            with self.assertRaises(ValueError):
                load_custom_agent_definitions(path)

    def test_manifest_round_trip_preserves_disabled_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            saved = save_custom_agent_manifest({
                "version": 1,
                "agents": [
                    {"id": "custom/enabled", "name": "Enabled"},
                    {"id": "custom/disabled", "name": "Disabled", "enabled": False},
                ],
            }, path)
            loaded = load_custom_agent_manifest(path)
            enabled_ids = [agent.id for agent in load_custom_agent_definitions(path)]

        self.assertEqual(saved, loaded)
        self.assertEqual(len(loaded["agents"]), 2)
        self.assertEqual(enabled_ids, ["custom/enabled"])

    def test_invalid_manifest_does_not_overwrite_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            original = json.dumps({"version": 1, "agents": [{"id": "custom/keep", "name": "Keep"}]})
            path.write_text(original, encoding="utf-8")
            with self.assertRaises(ValueError):
                save_custom_agent_manifest({
                    "version": 1,
                    "agents": [{"id": "custom/unsafe", "name": "Unsafe", "command": "whoami"}],
                }, path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(list(path.parent.glob("agents.json.*.tmp")), [])

    def test_manifest_size_limit_is_enforced_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "agents.json"
            with self.assertRaisesRegex(ValueError, "dépasse"):
                save_custom_agent_manifest({
                    "version": 1,
                    "agents": [{"id": "custom/large", "name": "Large", "description": "x" * MAX_FILE_BYTES}],
                }, path)
            self.assertFalse(path.exists())

    def test_environment_path_is_respected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "configured.json"
            path.write_text(json.dumps({"version": 1, "agents": [{
                "id": "custom/env-agent", "name": "Environment agent"
            }]}), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(path)}):
                agents = load_custom_agent_definitions()
        self.assertEqual([agent.id for agent in agents], ["custom/env-agent"])


if __name__ == "__main__":
    unittest.main()
