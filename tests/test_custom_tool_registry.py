from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.core import load_custom_tool_definitions


class CustomToolRegistryTests(unittest.TestCase):
    def test_missing_manifest_is_empty_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            self.assertEqual(load_custom_tool_definitions(path), [])
            self.assertFalse(path.exists())

    def test_loads_aliases_with_explicit_default_deny_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            path.write_text(json.dumps({
                "version": 1,
                "tools": [{
                    "id": "custom/system-summary",
                    "name": "System summary",
                    "description": "Read basic host metadata",
                    "adapter": "system_info",
                    "capabilities": ["system.info"],
                }],
            }), encoding="utf-8")
            tools = load_custom_tool_definitions(path)

        self.assertEqual(len(tools), 1)
        tool = tools[0]
        self.assertEqual(tool.id, "custom/system-summary")
        self.assertEqual(tool.configuration["adapter_type"], "system_info")
        self.assertEqual(tool.configuration["permission_resource"], "tool:custom/system-summary")
        self.assertEqual(tool.configuration["permission_action"], "read")
        self.assertEqual(tool.configuration["risk_level"], "low")
        self.assertTrue(tool.enabled)

    def test_rejects_unknown_fields_and_unapproved_adapter_types(self) -> None:
        cases = [
            {"id": "custom/x", "name": "Tool", "adapter": "system_info", "extra": "value"},
            {"id": "custom/x", "name": "Tool", "adapter": "unapproved"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entry in enumerate(cases):
                path = Path(directory) / f"invalid-{index}.json"
                path.write_text(json.dumps({"version": 1, "tools": [entry]}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_tool_definitions(path)

    def test_rejects_unsafe_or_duplicate_ids(self) -> None:
        cases = [
            [{"id": "custom/../escape", "name": "Escape", "adapter": "system_info"}],
            [
                {"id": "custom/same", "name": "One", "adapter": "system_info"},
                {"id": "custom/same", "name": "Two", "adapter": "system_info"},
            ],
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entries in enumerate(cases):
                path = Path(directory) / f"invalid-{index}.json"
                path.write_text(json.dumps({"version": 1, "tools": entries}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_tool_definitions(path)

    def test_rejects_oversized_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            path.write_bytes(b" " * (1_048_577))
            with self.assertRaises(ValueError):
                load_custom_tool_definitions(path)


if __name__ == "__main__":
    unittest.main()
