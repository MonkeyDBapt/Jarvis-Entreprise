import tempfile
import unittest
from pathlib import Path

from jarvis.core import SecurityController, ToolRegistry
from jarvis.tools import (
    BUILTIN_TOOLS,
    FileReadAdapter,
    GitHubReadAdapter,
    HttpGetAdapter,
    ToolIntegration,
    ToolIntegrationError,
)


class ToolIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.security = SecurityController()
        self.registry = ToolRegistry()
        for tool in BUILTIN_TOOLS:
            self.registry.register(tool)
        self.integration = ToolIntegration(self.registry, self.security)

    def test_file_read_is_bounded_to_allowed_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "note.txt"
            target.write_text("hello", encoding="utf-8")
            outside = root.parent / "outside.txt"
            outside.write_text("secret", encoding="utf-8")
            self.integration.register_adapter(FileReadAdapter([root]))
            self.security.allow("tester", "read", "tool:file_read")

            result = self.integration.execute(
                "tester", "file_read", {"path": "note.txt"}
            )
            self.assertEqual(result["content"], "hello")

            with self.assertRaises(PermissionError):
                self.integration.execute(
                    "tester", "file_read", {"path": str(outside)}
                )

    def test_file_read_denies_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            outside = Path(tmp) / "outside.txt"
            outside.write_text("secret", encoding="utf-8")
            link = root / "escape.txt"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Les symlinks ne sont pas disponibles dans cet environnement.")

            self.integration.register_adapter(FileReadAdapter([root]))
            self.security.allow("tester", "read", "tool:file_read")

            with self.assertRaises(PermissionError):
                self.integration.execute(
                    "tester", "file_read", {"path": str(link)}
                )

    def test_tool_permission_is_default_deny(self):
        self.integration.register_adapter(
            FileReadAdapter([Path(tempfile.gettempdir())])
        )
        with self.assertRaises(PermissionError):
            self.integration.execute(
                "tester", "file_read", {"path": "missing.txt"}
            )

    def test_http_requires_explicit_https_host(self):
        adapter = HttpGetAdapter(["example.com"])
        self.integration.register_adapter(adapter)
        self.security.allow("tester", "read", "tool:http_get")

        with self.assertRaises(PermissionError):
            self.integration.execute(
                "tester", "http_get", {"url": "http://example.com/"}
            )

        with self.assertRaises(PermissionError):
            self.integration.execute(
                "tester", "http_get", {"url": "https://not-allowed.example/"}
            )

    def test_github_rejects_unsupported_operation(self):
        adapter = GitHubReadAdapter()
        self.integration.register_adapter(adapter)
        self.security.allow("tester", "read", "tool:github_read")

        with self.assertRaises(ValueError):
            self.integration.execute(
                "tester",
                "github_read",
                {
                    "operation": "create_issue",
                    "owner": "MonkeyDBapt",
                    "repo": "Jarvis-Entreprise",
                },
            )

    def test_github_adapter_is_read_only(self):
        adapter = GitHubReadAdapter()
        self.integration.register_adapter(adapter)
        self.security.allow("tester", "read", "tool:github_read")

        with self.assertRaises(ValueError):
            adapter.execute(
                {
                    "operation": "write",
                    "owner": "MonkeyDBapt",
                    "repo": "Jarvis-Entreprise",
                }
            )

    def test_missing_adapter_fails_closed(self):
        self.security.allow("tester", "read", "tool:file_read")
        with self.assertRaises(ToolIntegrationError):
            self.integration.execute(
                "tester", "file_read", {"path": "anything.txt"}
            )


if __name__ == "__main__":
    unittest.main()
