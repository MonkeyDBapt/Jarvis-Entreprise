from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from jarvis.core import SecurityController
from jarvis.integrations import GitHubIntegration, WebIntegration, build_tool_environment


class DefaultToolAllowlistTests(unittest.TestCase):
    def test_default_tool_environment_builds_with_deny_all_network_policies(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(filesystem_root=Path(directory) / "sandbox")

        self.assertTrue(environment.registry.contains("http_get"))
        self.assertTrue(environment.registry.contains("github_read"))
        self.assertTrue(environment.boundary.has_adapter("http_get"))
        self.assertFalse(environment.security.is_allowed("agent", "read", "tool:github_read"))
        self.assertFalse(environment.security.is_allowed("agent", "read", "tool:http_get"))

    def test_empty_web_allowlist_denies_before_network_access(self) -> None:
        integration = WebIntegration(allowed_hosts=[])
        with self.assertRaisesRegex(PermissionError, "host is not in the configured allowlist"):
            integration.get_text("https://example.com")

    def test_missing_github_allowlist_denies_before_network_access(self) -> None:
        integration = GitHubIntegration()
        with self.assertRaisesRegex(PermissionError, "outside the configured GitHub allowlist"):
            integration.repository("example", "private-repository")

    def test_tool_environment_reuses_supplied_security_controller(self) -> None:
        controller = SecurityController()
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(
                filesystem_root=Path(directory) / "sandbox",
                security_controller=controller,
            )
        self.assertIs(controller, environment.security)
        self.assertIs(controller, environment.boundary.security)


if __name__ == "__main__":
    unittest.main()
