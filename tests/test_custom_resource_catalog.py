from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.core import ResourceKind, load_custom_resource_descriptors


class CustomResourceCatalogTests(unittest.TestCase):
    def test_missing_file_means_empty_registry_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            self.assertEqual(load_custom_resource_descriptors(path), [])
            self.assertFalse(path.exists())

    def test_loads_safe_metadata_and_preserves_disabled_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resources.json"
            path.write_text(json.dumps({
                "version": 1,
                "resources": [{
                    "id": "custom/weather-feed",
                    "kind": "service",
                    "name": "Weather feed",
                    "description": "Optional weather source",
                    "capabilities": ["weather.read", "forecast"],
                    "enabled": False,
                }],
            }), encoding="utf-8")

            resources = load_custom_resource_descriptors(path)

        self.assertEqual(len(resources), 1)
        resource = resources[0]
        self.assertEqual(resource.id, "custom/weather-feed")
        self.assertIs(resource.kind, ResourceKind.SERVICE)
        self.assertEqual(resource.capabilities, ("weather.read", "forecast"))
        self.assertFalse(resource.enabled)
        self.assertEqual(resource.metadata, {"catalog_source": "custom_resource_registry"})

    def test_rejects_unknown_fields_endpoints_and_secret_like_text(self) -> None:
        cases = [
            {"id": "custom/service", "kind": "service", "name": "Service", "endpoint": "http://127.0.0.1"},
            {"id": "custom/service", "kind": "service", "name": "Service", "api_key": "secret"},
            {"id": "custom/service", "kind": "service", "name": "Service", "description": "endpoint https://example.test"},
            {"id": "custom/service", "kind": "service", "name": "Service", "description": "api_key=secret"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entry in enumerate(cases):
                path = Path(directory) / f"resources-{index}.json"
                path.write_text(json.dumps({"version": 1, "resources": [entry]}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_resource_descriptors(path)

    def test_rejects_reserved_kinds_and_unsafe_or_duplicate_ids(self) -> None:
        cases = [
            [{"id": "custom/model", "kind": "model", "name": "Model"}],
            [{"id": "custom/../escape", "kind": "service", "name": "Escape"}],
            [
                {"id": "custom/same", "kind": "service", "name": "One"},
                {"id": "custom/same", "kind": "service", "name": "Two"},
            ],
        ]
        with tempfile.TemporaryDirectory() as directory:
            for index, entries in enumerate(cases):
                path = Path(directory) / f"invalid-{index}.json"
                path.write_text(json.dumps({"version": 1, "resources": entries}), encoding="utf-8")
                with self.subTest(index=index), self.assertRaises(ValueError):
                    load_custom_resource_descriptors(path)

    def test_rejects_non_utf8_registry_without_leaking_decode_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resources.json"
            path.write_bytes(b"\\xff\\xfe")
            with self.assertRaises(ValueError):
                load_custom_resource_descriptors(path)

    def test_rejects_unsupported_schema_and_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resources.json"
            path.write_text(json.dumps({"version": 2, "resources": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_custom_resource_descriptors(path)
            path.write_text(" " * (1_048_577), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_custom_resource_descriptors(path)


if __name__ == "__main__":
    unittest.main()
