from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.core import (
    load_custom_tool_definitions,
    load_custom_tool_manifest,
    save_custom_tool_manifest,
)


class CustomToolManifestTests(unittest.TestCase):
    def test_save_and_reload_validated_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            manifest = {
                "version": 1,
                "tools": [{
                    "id": "custom/system-summary",
                    "name": "System summary",
                    "description": "Read basic host metadata",
                    "adapter": "system_info",
                    "capabilities": ["system.info"],
                    "enabled": True,
                }],
            }
            saved = save_custom_tool_manifest(manifest, path)
            self.assertEqual(saved, manifest)
            self.assertEqual(load_custom_tool_manifest(path), manifest)
            self.assertEqual(len(load_custom_tool_definitions(path)), 1)

    def test_invalid_manifest_does_not_replace_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            original = {"version": 1, "tools": []}
            path.write_text(json.dumps(original), encoding="utf-8")
            invalid = {
                "version": 1,
                "tools": [{
                    "id": "custom/unsafe",
                    "name": "Unsafe",
                    "description": "",
                    "adapter": "arbitrary_shell",
                    "capabilities": [],
                }],
            }
            with self.assertRaises(ValueError):
                save_custom_tool_manifest(invalid, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_missing_manifest_returns_empty_without_creating_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tools.json"
            self.assertEqual(load_custom_tool_manifest(path), {"version": 1, "tools": []})
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
