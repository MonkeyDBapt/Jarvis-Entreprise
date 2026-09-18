import unittest

from jarvis.core import SecurityController, Tool, ToolRegistry
from jarvis.tools import ToolIntegration, ToolIntegrationError


class _EchoAdapter:
    tool_id = "echo"

    def execute(self, payload=None):
        return payload


class Block5ToolIntegrationTests(unittest.TestCase):
    def _integration(self):
        registry = ToolRegistry()
        registry.register(
            Tool(
                id="echo",
                name="Echo",
                configuration={
                    "permission_action": "execute",
                    "permission_resource": "tool:echo",
                },
            )
        )
        security = SecurityController()
        return ToolIntegration(registry, security), security

    def test_execution_requires_explicit_permission(self):
        integration, security = self._integration()
        integration.register_adapter(_EchoAdapter())

        with self.assertRaises(PermissionError):
            integration.execute("user", "echo", "blocked")

        security.allow("user", "execute", "tool:echo")
        self.assertEqual(integration.execute("user", "echo", "ok"), "ok")

    def test_unknown_adapter_is_not_executable(self):
        integration, security = self._integration()
        security.allow("user", "execute", "tool:echo")

        with self.assertRaises(ToolIntegrationError):
            integration.execute("user", "echo", "missing")

    def test_duplicate_adapter_is_rejected(self):
        integration, _ = self._integration()
        integration.register_adapter(_EchoAdapter())
        with self.assertRaises(ValueError):
            integration.register_adapter(_EchoAdapter())


if __name__ == "__main__":
    unittest.main()
