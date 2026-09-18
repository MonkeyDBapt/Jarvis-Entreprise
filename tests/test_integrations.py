import tempfile
import unittest
from pathlib import Path

from jarvis.integrations import build_tool_environment
from jarvis.integrations.github import GitHubIntegration
from jarvis.integrations.filesystem import FileSystemIntegration


class IntegrationBoundaryTests(unittest.TestCase):
    def test_environment_registers_initial_tools_without_granting_permissions(self):
        with tempfile.TemporaryDirectory() as root:
            env = build_tool_environment(
                filesystem_root=root,
                web_allowed_hosts={"example.com"},
                github_allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"},
            )

            self.assertEqual(
                {"file_read", "http_get", "github_read", "system_info"},
                {tool.id for tool in env.registry.list_tools()},
            )
            for tool_id in ("file_read", "http_get", "github_read", "system_info"):
                self.assertTrue(env.boundary.has_adapter(tool_id))
                self.assertFalse(env.boundary.can_execute("subject-1", tool_id))

    def test_filesystem_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            integration = FileSystemIntegration(root)
            with self.assertRaises(PermissionError):
                integration.read_text("../outside.txt")

    def test_github_repository_allowlist_is_enforced(self):
        integration = GitHubIntegration(
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"}
        )
        with self.assertRaises(PermissionError):
            integration.repository("octocat", "Hello-World")

    def test_filesystem_write_remains_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as root:
            integration = FileSystemIntegration(root)
            with self.assertRaises(PermissionError):
                integration.write_text("x.txt", "blocked")
            self.assertFalse(Path(root, "x.txt").exists())


if __name__ == "__main__":
    unittest.main()
