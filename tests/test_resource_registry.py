"""Tests for the central JARVIS resource inventory."""

from unittest import TestCase

from jarvis.core import (
    Agent,
    AgentRegistry,
    Capability,
    CapabilityRegistry,
    Resource,
    ResourceLocation,
    ResourceRegistry,
    ResourceStatus,
    ResourceType,
    Tool,
    ToolRegistry,
)
from jarvis.intelligence import Model, ModelRegistry


class ResourceRegistryTests(TestCase):
    def test_generic_resources_can_be_registered_and_queried(self):
        registry = ResourceRegistry()
        registry.register(Resource(
            id="memory.main",
            type=ResourceType.MEMORY,
            name="Main memory",
            status=ResourceStatus.AVAILABLE,
            location=ResourceLocation.LOCAL,
        ))
        registry.register(Resource(
            id="service.remote",
            type=ResourceType.SERVICE,
            name="Remote service",
            status=ResourceStatus.UNAVAILABLE,
            location=ResourceLocation.REMOTE,
        ))

        self.assertEqual(registry.list_by_type(ResourceType.MEMORY)[0].id, "memory.main")
        self.assertEqual(registry.find(status=ResourceStatus.UNAVAILABLE)[0].id, "service.remote")

    def test_specialized_registries_are_mirrored_without_replacement(self):
        agents = AgentRegistry()
        agents.register(Agent("agent-a", "Agent A", capabilities=["reasoning"]))

        capabilities = CapabilityRegistry()
        capabilities.register(Capability("reasoning", "Reasoning"))

        tools = ToolRegistry()
        tools.register(Tool("calculator", "Calculator", description="Calculates expressions."))

        models = ModelRegistry()
        models.register(Model("model-a", "Model A", "provider", "provider/model-a"))

        resources = ResourceRegistry()
        resources.sync_registry(agents, ResourceType.AGENT)
        resources.sync_registry(capabilities, ResourceType.CAPABILITY)
        resources.sync_registry(tools, ResourceType.TOOL)
        resources.sync_registry(models, ResourceType.MODEL)

        self.assertTrue(agents.contains("agent-a"))
        self.assertTrue(capabilities.contains("reasoning"))
        self.assertTrue(tools.contains("calculator"))
        self.assertTrue(models.contains("model-a"))
        self.assertEqual(
            {r.type for r in resources.list()},
            {ResourceType.AGENT, ResourceType.CAPABILITY, ResourceType.TOOL, ResourceType.MODEL},
        )
        self.assertEqual(resources.get("agent-a").capabilities, ("reasoning",))

    def test_duplicate_registration_is_rejected(self):
        registry = ResourceRegistry()
        resource = Resource("x", ResourceType.OTHER, "X")
        registry.register(resource)
        with self.assertRaises(ValueError):
            registry.register(resource)
