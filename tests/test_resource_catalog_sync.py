from __future__ import annotations

import unittest

from jarvis.core import (
    Agent,
    AgentRegistry,
    Capability,
    CapabilityRegistry,
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
    SpecializedBrick,
    SpecializedBrickRegistry,
    Tool,
    ToolRegistry,
)
from jarvis.core.resource_catalog_sync import synchronize_resource_catalog
from jarvis.intelligence import Model, ModelCapability, ModelRegistry, ModelType


class ResourceCatalogSynchronizationTests(unittest.TestCase):
    def test_synchronizes_namespaced_ids_across_registries(self) -> None:
        models = ModelRegistry()
        models.register(Model(
            id="shared",
            name="Local model",
            provider="ollama",
            model_id="qwen3:4b",
            model_type=ModelType.LLM,
            capabilities=(ModelCapability.TEXT_GENERATION,),
        ))
        agents = AgentRegistry()
        agents.register(Agent("shared", "Research agent", role="research", capabilities=["web.search"]))
        capabilities = CapabilityRegistry()
        capabilities.register(Capability("web.search", "Web search", risk_level="low"))
        tools = ToolRegistry()
        tools.register(Tool("search", "Search", capabilities=("web.search",), enabled=False))
        bricks = SpecializedBrickRegistry()
        bricks.register(SpecializedBrick("web", "Web brick", "web", capabilities=["web.search"]))

        catalog = synchronize_resource_catalog(
            ResourceCatalog(),
            models=models,
            agents=agents,
            capabilities=capabilities,
            tools=tools,
            bricks=bricks,
        )

        self.assertEqual(
            {item.id for item in catalog.list()},
            {
                "model/shared",
                "agent/shared",
                "capability/web.search",
                "tool/search",
                "brick/web",
            },
        )
        self.assertEqual(catalog.get("model/shared").kind, ResourceKind.MODEL)
        self.assertEqual(catalog.get("agent/shared").kind, ResourceKind.AGENT)
        self.assertEqual(catalog.get("tool/search").enabled, False)
        self.assertEqual(catalog.find_capability("web.search")[0].id, "agent/shared")

    def test_sync_is_idempotent_and_removes_stale_items_only_for_supplied_domains(self) -> None:
        catalog = ResourceCatalog([
            ResourceDescriptor("model/old", ResourceKind.MODEL, "Old model"),
            ResourceDescriptor("agent/keep", ResourceKind.AGENT, "Keep agent"),
            ResourceDescriptor("service/custom", ResourceKind.SERVICE, "Custom service"),
        ])
        models = ModelRegistry()
        models.register(Model("new", "New model", "local", "new-v1"))

        synchronize_resource_catalog(catalog, models=models)
        synchronize_resource_catalog(catalog, models=models)

        self.assertFalse(catalog.contains("model/old"))
        self.assertTrue(catalog.contains("model/new"))
        self.assertTrue(catalog.contains("agent/keep"))
        self.assertTrue(catalog.contains("service/custom"))
        self.assertEqual(len(catalog), 3)

    def test_empty_registry_removes_previous_entries_in_its_namespace(self) -> None:
        catalog = ResourceCatalog([
            ResourceDescriptor("tool/old", ResourceKind.TOOL, "Old tool"),
            ResourceDescriptor("service/keep", ResourceKind.SERVICE, "Service"),
        ])

        synchronize_resource_catalog(catalog, tools=ToolRegistry())

        self.assertFalse(catalog.contains("tool/old"))
        self.assertTrue(catalog.contains("service/keep"))

    def test_catalog_metadata_excludes_model_configuration_and_secrets(self) -> None:
        models = ModelRegistry()
        models.register(Model(
            id="private",
            name="Private endpoint",
            provider="custom",
            model_id="model-v1",
            configuration={
                "provider_configuration": {
                    "base_url": "http://127.0.0.1:1234/v1",
                    "api_key": "do-not-copy-this",
                },
                "secret_refs": {"api_key": "env:JARVIS_TEST_KEY"},
            },
        ))
        tools = ToolRegistry()
        tools.register(Tool(
            "private-tool",
            "Private tool",
            configuration={
                "risk_level": "low",
                "permission_action": "execute",
                "api_key": "do-not-copy-this-either",
            },
        ))

        catalog = synchronize_resource_catalog(ResourceCatalog(), models=models, tools=tools)
        model_descriptor = catalog.get("model/private")
        tool_descriptor = catalog.get("tool/private-tool")
        serialized = repr((model_descriptor, tool_descriptor))

        self.assertNotIn("do-not-copy-this", serialized)
        self.assertNotIn("JARVIS_TEST_KEY", serialized)
        self.assertNotIn("127.0.0.1", serialized)
        self.assertEqual(model_descriptor.metadata["provider"], "custom")
        self.assertEqual(tool_descriptor.constraints["risk_level"], "low")

    def test_rejects_duplicate_desired_ids_before_mutating_catalog(self) -> None:
        catalog = ResourceCatalog([
            ResourceDescriptor("model/keep", ResourceKind.MODEL, "Keep"),
        ])
        models = ModelRegistry()
        # Malformed registries are not expected in production, but sync should
        # still be atomic if a caller bypasses the registry's public contract.
        models._models["first"] = Model("keep", "First", "local", "v1")  # type: ignore[attr-defined]
        models._models["second"] = Model("keep", "Second", "local", "v2")  # type: ignore[attr-defined]

        with self.assertRaises(ValueError):
            synchronize_resource_catalog(catalog, models=models)

        self.assertTrue(catalog.contains("model/keep"))
        self.assertEqual(catalog.get("model/keep").name, "Keep")


if __name__ == "__main__":
    unittest.main()
