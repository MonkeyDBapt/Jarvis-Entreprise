import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from jarvis.integrations import build_tool_environment
from jarvis.integrations.github import GitHubIntegration
from jarvis.integrations.filesystem import FileSystemIntegration
from jarvis.integrations.tool_boundary import ToolIntegrationBoundary, build_default_tool_registry
from jarvis.core import SecurityController
from jarvis.orchestrator.agent_tools import AgentToolbox, READ_TOOLS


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

    def test_github_adapter_executes_allowlisted_file_reads(self):
        integration = GitHubIntegration(
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"}
        )
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"name":"README.md","type":"file"}'

        with patch("jarvis.integrations.github.urlopen", return_value=response) as urlopen_mock:
            result = integration.execute({
                "action": "file",
                "owner": "MonkeyDBapt",
                "repo": "Jarvis-Entreprise",
                "path": "README.md",
                "ref": "main",
            })

        self.assertEqual(result, {"name": "README.md", "type": "file"})
        self.assertEqual(response.read.call_args.args[0], integration.max_bytes + 1)
        urlopen_mock.assert_called_once()

    def test_github_adapter_executes_allowlisted_repository_reads(self):
        integration = GitHubIntegration(
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"}
        )
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"full_name":"MonkeyDBapt/Jarvis-Entreprise"}'

        with patch("jarvis.integrations.github.urlopen", return_value=response):
            result = integration.execute({
                "action": "repository",
                "owner": "MonkeyDBapt",
                "repo": "Jarvis-Entreprise",
            })

        self.assertEqual(result["full_name"], "MonkeyDBapt/Jarvis-Entreprise")

    def test_github_response_size_is_bounded(self):
        integration = GitHubIntegration(
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"},
            max_bytes=8,
        )
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b'{"name":"too large"}'

        with patch("jarvis.integrations.github.urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "size limit"):
                integration.execute({
                    "action": "repository",
                    "owner": "MonkeyDBapt",
                    "repo": "Jarvis-Entreprise",
                })

    def test_github_adapter_rejects_invalid_actions_and_payloads(self):
        integration = GitHubIntegration(
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"}
        )
        with self.assertRaises(TypeError):
            integration.execute(None)
        with self.assertRaisesRegex(ValueError, "action"):
            integration.execute({
                "action": "delete",
                "owner": "MonkeyDBapt",
                "repo": "Jarvis-Entreprise",
            })

    def test_tool_adapter_contract_is_checked_at_registration(self):
        class IncompleteAdapter:
            tool_id = "github_read"

        boundary = ToolIntegrationBoundary(
            build_default_tool_registry(),
            SecurityController(),
        )
        with self.assertRaisesRegex(TypeError, "execute"):
            boundary.register_adapter(IncompleteAdapter())  # type: ignore[arg-type]

    def test_github_read_is_offered_when_explicitly_assigned(self):
        self.assertIn("github_read", READ_TOOLS)
        self.assertEqual(AgentToolbox.offered(("github_read",)), ("github_read",))


if __name__ == "__main__":
    unittest.main()
