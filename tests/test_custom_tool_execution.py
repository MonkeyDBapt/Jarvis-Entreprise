from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jarvis.integrations import build_tool_environment
from jarvis.tools.integration import ToolIntegrationError


class CustomToolExecutionTests(unittest.TestCase):
    def test_custom_tool_uses_allowlisted_adapter_and_requires_own_permission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "tools.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "tools": [{
                    "id": "custom/system-summary",
                    "name": "System summary",
                    "description": "Read basic host metadata",
                    "adapter": "system_info",
                    "capabilities": ["system.info"],
                }],
            }), encoding="utf-8")
            environment = build_tool_environment(
                filesystem_root=root / "sandbox",
                custom_tools_path=manifest,
                web_allowed_hosts={"example.com"},
            )

            self.assertTrue(environment.registry.contains("custom/system-summary"))
            self.assertTrue(environment.boundary.has_adapter("custom/system-summary"))
            self.assertTrue(environment.catalog.contains("custom/system-summary"))
            self.assertFalse(environment.boundary.can_execute("user-1", "custom/system-summary"))
            with self.assertRaises(PermissionError):
                environment.boundary.execute("user-1", "custom/system-summary")

            environment.security.allow(
                "user-1", "read", "tool:custom/system-summary"
            )
            result = environment.boundary.execute("user-1", "custom/system-summary")

        self.assertIn("platform", result)
        self.assertIn("python_version", result)

    def test_disabled_custom_tool_cannot_execute_even_with_permission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "tools.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "tools": [{
                    "id": "custom/disabled-system",
                    "name": "Disabled system tool",
                    "adapter": "system_info",
                    "enabled": False,
                }],
            }), encoding="utf-8")
            environment = build_tool_environment(
                filesystem_root=root / "sandbox",
                custom_tools_path=manifest,
                web_allowed_hosts={"example.com"},
            )
            environment.security.allow(
                "user-1", "read", "tool:custom/disabled-system"
            )
            with self.assertRaises(ToolIntegrationError):
                environment.boundary.execute("user-1", "custom/disabled-system")


if __name__ == "__main__":
    unittest.main()
