import tempfile
import unittest
from pathlib import Path

from jarvis.core import (
    ExecutionErrorKind,
    ExecutionStatus,
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
)
from jarvis.integrations import build_tool_environment
from jarvis.orchestrator import JarvisOrchestrator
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

    def test_default_environment_exposes_tools_through_generic_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(
                filesystem_root=Path(directory),
                web_allowed_hosts={"example.com"},
            )

        self.assertEqual(
            {"file_read", "http_get", "github_read", "system_info"},
            {resource.id for resource in environment.catalog.list(kind=ResourceKind.TOOL)},
        )
        self.assertEqual(
            ["file_read"],
            [resource.id for resource in environment.catalog.find_capability("file.read")],
        )
        self.assertEqual(
            ["http_get"],
            [resource.id for resource in environment.catalog.find_capability("web.read")],
        )
        self.assertFalse(environment.security.is_allowed("user", "read", "tool:file_read"))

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


    def test_orchestrator_lists_checks_and_executes_tools_through_shared_security(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(filesystem_root=Path(directory))
            orchestrator = JarvisOrchestrator(tool_environment=environment)

            self.assertIn("file_read", {tool.id for tool in orchestrator.list_tools()})
            self.assertFalse(orchestrator.can_execute_tool("user", "system_info"))
            denied = orchestrator.execute_tool("user", "system_info")
            self.assertEqual(ExecutionStatus.DENIED, denied.status)

            orchestrator.security_controller.allow("user", "read", "tool:system_info")
            self.assertTrue(orchestrator.can_execute_tool("user", "system_info"))
            allowed = orchestrator.execute_tool("user", "system_info")
            self.assertTrue(allowed.ok)

    def test_dynamic_tool_installation_updates_catalog_and_capabilities_without_granting_access(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(filesystem_root=Path(directory))
            orchestrator = JarvisOrchestrator(tool_environment=environment)
            tool = Tool(
                id="echo",
                name="Echo",
                description="Test adapter",
                capabilities=("text.echo",),
                configuration={
                    "permission_action": "execute",
                    "permission_resource": "tool:echo",
                    "risk_level": "low",
                },
            )

            descriptor = orchestrator.install_tool(tool, _EchoAdapter())

            self.assertEqual("echo", descriptor.id)
            self.assertEqual("echo", environment.catalog.get("echo").id)
            self.assertIn("echo", {item.id for item in orchestrator.list_tools()})
            self.assertTrue(orchestrator.capability_registry.contains("echo"))
            self.assertFalse(orchestrator.can_execute_tool("user", "echo"))
            denied = orchestrator.execute_tool("user", "echo", "blocked")
            self.assertEqual(ExecutionStatus.DENIED, denied.status)

            orchestrator.security_controller.allow("user", "execute", "tool:echo")
            self.assertTrue(orchestrator.can_execute_tool("user", "echo"))
            allowed = orchestrator.execute_tool("user", "echo", "ok")
            self.assertTrue(allowed.ok)
            self.assertEqual("ok", allowed.value)

    def test_dynamic_tool_installation_preserves_existing_catalog_resource_on_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(filesystem_root=Path(directory))
            existing = ResourceDescriptor(
                id="echo",
                kind=ResourceKind.SERVICE,
                name="Existing service",
            )
            environment.catalog.register(existing)

            with self.assertRaises(ValueError):
                environment.install_tool(Tool(id="echo", name="Echo"), _EchoAdapter())

            self.assertIs(existing, environment.catalog.get("echo"))
            self.assertFalse(environment.registry.contains("echo"))

    def test_dynamic_tool_installation_rejects_mismatched_adapter_and_rolls_back(self):
        class WrongAdapter:
            tool_id = "different"

            def execute(self, payload=None):
                return payload

        with tempfile.TemporaryDirectory() as directory:
            environment = build_tool_environment(filesystem_root=Path(directory))
            orchestrator = JarvisOrchestrator(tool_environment=environment)
            tool = Tool(id="echo", name="Echo")

            with self.assertRaises(ValueError):
                orchestrator.install_tool(tool, WrongAdapter())

            self.assertFalse(environment.registry.contains("echo"))
            self.assertFalse(environment.catalog.contains("echo"))
            with self.assertRaises(KeyError):
                environment.boundary.has_adapter("echo")


if __name__ == "__main__":
    unittest.main()
