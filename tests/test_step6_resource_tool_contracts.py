import unittest

from jarvis.core import (
    ExecutionErrorKind,
    ExecutionStatus,
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
)
from jarvis.integrations.tool_boundary import ToolIntegrationBoundary
from jarvis.core import SecurityController, Tool, ToolRegistry


class _EchoAdapter:
    tool_id = "echo"

    def execute(self, payload=None):
        return payload


class Step6ResourceAndToolContractTests(unittest.TestCase):
    def test_resource_catalog_discovers_enabled_capabilities(self):
        catalog = ResourceCatalog(
            [
                ResourceDescriptor(
                    id="tool-a",
                    kind=ResourceKind.TOOL,
                    name="Tool A",
                    capabilities=("file.read", "text.read"),
                ),
                ResourceDescriptor(
                    id="tool-b",
                    kind=ResourceKind.TOOL,
                    name="Tool B",
                    capabilities=("file.write",),
                    enabled=False,
                ),
                ResourceDescriptor(
                    id="model-a",
                    kind=ResourceKind.MODEL,
                    name="Model A",
                    capabilities=("text.read",),
                ),
            ]
        )

        self.assertEqual(["tool-a"], [item.id for item in catalog.find_capability("file.read")])
        self.assertEqual(["tool-a", "model-a"], [item.id for item in catalog.find_capability("text.read")])
        self.assertEqual(["tool-a"], [item.id for item in catalog.list(kind=ResourceKind.TOOL, enabled_only=True)])

    def test_boundary_uses_normalized_result_without_breaking_raw_execute(self):
        registry = ToolRegistry()
        registry.register(
            Tool(
                id="echo",
                name="Echo",
                capabilities=("text.echo",),
                configuration={
                    "permission_action": "execute",
                    "permission_resource": "tool:echo",
                },
            )
        )
        security = SecurityController()
        boundary = ToolIntegrationBoundary(registry, security)
        boundary.register_adapter(_EchoAdapter())
        security.allow("user", "execute", "tool:echo")

        self.assertEqual("ok", boundary.execute("user", "echo", "ok"))

        result = boundary.execute_result("user", "echo", "ok")
        self.assertTrue(result.ok)
        self.assertEqual(ExecutionStatus.SUCCESS, result.status)
        self.assertEqual("ok", result.value)

    def test_denied_execution_is_normalized(self):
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
        boundary = ToolIntegrationBoundary(registry, SecurityController())
        boundary.register_adapter(_EchoAdapter())

        result = boundary.execute_result("user", "echo", "blocked")

        self.assertFalse(result.ok)
        self.assertEqual(ExecutionStatus.DENIED, result.status)
        self.assertEqual(ExecutionErrorKind.PERMISSION, result.error_kind)

    def test_legacy_boundary_is_the_same_execution_implementation(self):
        registry = ToolRegistry()
        registry.register(Tool(id="echo", name="Echo"))
        boundary = ToolIntegrationBoundary(registry, SecurityController())

        self.assertTrue(hasattr(boundary, "execute_result"))
        self.assertTrue(hasattr(boundary, "can_execute"))


if __name__ == "__main__":
    unittest.main()
