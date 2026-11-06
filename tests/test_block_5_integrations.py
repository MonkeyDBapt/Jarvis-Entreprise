import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core import SecurityController
from jarvis.integrations import (
    FileSystemIntegration,
    GitHubIntegration,
    SystemIntegration,
    ToolIntegrationBoundary,
    WebIntegration,
    build_default_tool_registry,
    make_tool_capability_handler,
)


class Block5IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.security = SecurityController()
        self.registry = build_default_tool_registry()

    def test_filesystem_is_sandboxed(self):
        with tempfile.TemporaryDirectory() as root:
            fs = FileSystemIntegration(root)
            Path(root, "note.txt").write_text("ok", encoding="utf-8")
            self.assertEqual(fs.read_text("note.txt"), "ok")
            with self.assertRaises(PermissionError):
                fs.read_text("../outside.txt")
            with self.assertRaises(PermissionError):
                fs.write_text("new.txt", "blocked")

    def test_filesystem_write_requires_explicit_enablement(self):
        with tempfile.TemporaryDirectory() as root:
            fs = FileSystemIntegration(root, allow_write=True)
            fs.write_text("nested/note.txt", "ok")
            self.assertEqual(fs.read_text("nested/note.txt"), "ok")

    def test_system_is_read_only(self):
        info = SystemIntegration().info()
        self.assertIn("platform", info)
        self.assertIn("python_version", info)

    def test_web_blocks_local_targets(self):
        web = WebIntegration(allowed_hosts={"example.com"})
        with self.assertRaises(PermissionError):
            web.get_text("http://127.0.0.1:8000")
        with self.assertRaises(PermissionError):
            web.get_text("http://localhost:8000")
        with self.assertRaises(PermissionError):
            web.get_text("https://not-allowed.example")

    def test_empty_web_allowlist_denies_all(self):
        web = WebIntegration(allowed_hosts=set())
        with self.assertRaisesRegex(PermissionError, "host is not in the configured allowlist"):
            web.get_text("https://example.com")

    def test_github_rejects_non_repository_paths(self):
        github = GitHubIntegration(allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"})
        with self.assertRaises(ValueError):
            github._get_json("/users/MonkeyDBapt")
        with self.assertRaises(ValueError):
            github.file("MonkeyDBapt", "Jarvis-Entreprise", "../secret.txt")

    def test_github_empty_allowlist_denies_all(self):
        for allowlist in (None, set(), []):
            github = GitHubIntegration(allowed_repositories=allowlist)
            with self.assertRaisesRegex(PermissionError, "outside the configured GitHub allowlist"):
                github.repository("MonkeyDBapt", "Jarvis-Entreprise")

    @patch("jarvis.integrations.github.urlopen")
    def test_github_repository_is_read_only_api_call(self, mocked_urlopen):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def read(self, *args):
                return b'{"name":"Jarvis-Entreprise"}'

        mocked_urlopen.return_value = Response()
        result = GitHubIntegration(
            token="secret",
            allowed_repositories={"MonkeyDBapt/Jarvis-Entreprise"},
        ).repository("MonkeyDBapt", "Jarvis-Entreprise")
        self.assertEqual(result["name"], "Jarvis-Entreprise")
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://api.github.com/repos/MonkeyDBapt/Jarvis-Entreprise",
        )
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")

    def test_tool_boundary_is_default_deny(self):
        boundary = ToolIntegrationBoundary(self.registry, self.security)
        boundary.register_adapter(SystemIntegration())
        with self.assertRaises(PermissionError):
            boundary.execute("tester", "system_info")

    def test_tool_capability_handler_preserves_capability_boundary(self):
        boundary = ToolIntegrationBoundary(self.registry, self.security)
        boundary.register_adapter(SystemIntegration())
        self.security.allow("tester", "read", "tool:system_info")
        handler = make_tool_capability_handler(boundary, "system_info")
        result = handler({"subject_id": "tester"})
        self.assertIn("platform", result)


if __name__ == "__main__":
    unittest.main()
