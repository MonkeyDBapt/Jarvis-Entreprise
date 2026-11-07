from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.core import (
    build_organization,
    load_organization_manifest,
    save_organization_manifest,
    validate_organization_manifest,
)


class OrganizationRegistryTests(unittest.TestCase):
    def test_missing_manifest_is_empty_without_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "organization.json"
            self.assertEqual(load_organization_manifest(path), {"version": 1, "poles": []})
            self.assertFalse(path.exists())

    def test_round_trip_and_build_organization_skeleton(self) -> None:
        document = {
            "version": 1,
            "poles": [{
                "id": "finance",
                "name": "Finance",
                "description": "Financial analysis",
                "teams": [{
                    "id": "analysis",
                    "name": "Analysis",
                    "description": "Budget and reporting",
                    "agent_ids": ["custom/finance-analyst", "jarvis-assistant"],
                }],
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "organization.json"
            saved = save_organization_manifest(document, path)
            loaded = load_organization_manifest(path)
        self.assertEqual(saved, loaded)
        organization = build_organization(loaded)
        self.assertEqual(organization.poles[0].id, "finance")
        self.assertEqual(organization.poles[0].teams[0].id, "analysis")
        self.assertEqual(organization.poles[0].teams[0].agents, [])

    def test_rejects_duplicate_ids_unknown_fields_and_invalid_agent_paths(self) -> None:
        cases = [
            {"version": 1, "poles": [
                {"id": "ops", "name": "Ops"},
                {"id": "ops", "name": "Duplicate"},
            ]},
            {"version": 1, "poles": [{
                "id": "ops", "name": "Ops",
                "teams": [
                    {"id": "same", "name": "One"},
                    {"id": "same", "name": "Two"},
                ],
            }]},
            {"version": 1, "poles": [{
                "id": "ops", "name": "Ops", "unexpected": True,
            }]},
            {"version": 1, "poles": [{
                "id": "ops", "name": "Ops",
                "teams": [{"id": "team", "name": "Team", "agent_ids": ["custom/../escape"]}],
            }]},
        ]
        for document in cases:
            with self.subTest(document=document), self.assertRaises(ValueError):
                validate_organization_manifest(document)

    def test_rejects_urls_secrets_and_control_characters(self) -> None:
        cases = [
            {"version": 1, "poles": [{"id": "ops", "name": "Ops", "description": "https://example.com"}]},
            {"version": 1, "poles": [{"id": "ops", "name": "Ops", "description": "password: exposed"}]},
            {"version": 1, "poles": [{"id": "ops", "name": "Bad\nName"}]},
        ]
        for document in cases:
            with self.subTest(document=document), self.assertRaises(ValueError):
                validate_organization_manifest(document)

    def test_invalid_save_does_not_overwrite_existing_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "organization.json"
            original = json.dumps({"version": 1, "poles": [{"id": "keep", "name": "Keep"}]})
            path.write_text(original, encoding="utf-8")
            with self.assertRaises(ValueError):
                save_organization_manifest({"version": 1, "poles": [{"id": "../bad", "name": "Bad"}]}, path)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(list(path.parent.glob("organization.json.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
