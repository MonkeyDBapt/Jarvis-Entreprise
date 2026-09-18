import unittest
from unittest.mock import patch

from jarvis.integrations.filesystem import FileSystemIntegration
from jarvis.integrations.github import GitHubIntegration
from jarvis.integrations.system import SystemIntegration
from jarvis.integrations.web import WebIntegration\nfrom jarvis.integrations import (\n    ToolIntegrationBoundary,\n    build_default_tool_registry,\n    make_tool_capability_handler,\n)

class Block5IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.security = SecurityController()
        self.registry = build_default_tool_registry()
    def test_filesystem_is_sandboxed(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as root:
            fs = FileSystemIntegration(root)
            Path(root, "note.txt").write_text("ok", encoding="utf-8")
            self.assertEqual(fs.read_text("note.txt"), "ok")
            with self.assertRaises(PermissionError):
                fs.read_text("../outside.txt")
            with self.assertRaises(PermissionError):
                fs.write_text("new.txt", "blocked")

    def test_filesystem_write_requires_explicit_enablement(self):
        import tempfile

        with tempfile.TemporaryDirectory() as root:
            fs = FileSystemIntegration(root, allow_write=True)
            fs.write_text("nested/note.txt", "ok")
            self.assertEqual(fs.read_text("nested/note.txt"), "ok")

    def test_system_is_read_only(self):
        info = SystemIntegration().info()
        self.assertIn("platform", info)
        self.assertIn("python_version", info)

    def test_web_blocks_local_targets(self):
        web = WebIntegration()
        with self.assertRaises(PermissionError):
            web.get_text("http://127.0.0.1:8000")
        with self.assertRaises(PermissionError):
            web.get_text("http://localhost:8000")

    def test_github_rejects_non_repository_paths(self):
        github = GitHubIntegration()
        with self.assertRaises(ValueError):
            github._get_json("/users/MonkeyDBapt")
        with self.assertRaises(ValueError):
            github.file("MonkeyDBapt", "Jarvis-Entreprise", "../secret.txt")

    @patch("jarvis.integrations.github.urlopen")
    def test_github_repository_is_read_only_api_call(self, mocked_urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def read(self): return b'{"name":"Jarvis-Entreprise"}'

        mocked_urlopen.return_value = Response()
        result = GitHubIntegration(token="secret").repository("MonkeyDBapt", "Jarvis-Entreprise")
        self.assertEqual(result["name"], "Jarvis-Entreprise")
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/MonkeyDBapt/Jarvis-Entreprise")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")

    @patch("jarvis.integrations.github.urlopen")
    def test_github_file_ref_is_supported_without_unvalidated_query_input(self, mocked_urlopen):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def read(self): return b'{"name":"README.md"}'

        mocked_urlopen.return_value = Response()
        GitHubIntegration().file("MonkeyDBapt", "Jarvis-Entreprise", "README.md", ref="main")
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/MonkeyDBapt/Jarvis-Entreprise/contents/README.md?ref=main")


    def test_tool_boundary_is_default_deny(self):
        from jarvis.integrations import SystemIntegration

        boundary = ToolIntegrationBoundary(self.registry, self.security)
        boundary.register_adapter(SystemIntegration())
        with self.assertRaises(PermissionError):
            boundary.execute("tester", "system_info")

    def test_tool_capability_handler_preserves_capability_boundary(self):
        from jarvis.integrations import SystemIntegration

        boundary = ToolIntegrationBoundary(self.registry, self.security)
        boundary.register_adapter(SystemIntegration())
        self.security.allow("tester", "read", "tool:system_info")
        handler = make_tool_capability_handler(boundary, "system_info")
        result = handler({"subject_id": "tester"})
        self.assertIn("platform", result)


if __name__ == "__main__":
    unittest.main()
