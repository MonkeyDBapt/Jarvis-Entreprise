"""Controlled synchronization of specialized registries into a generic resource catalog.

The specialized registries remain authoritative. The catalog is a rebuildable
metadata snapshot and must never receive raw provider configuration or secrets.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

from .agent_registry import AgentRegistry
from .brick_registry import SpecializedBrickRegistry
from .capability_registry import CapabilityRegistry
from .resource import ResourceCatalog, ResourceDescriptor, ResourceKind
from .tool_registry import ToolRegistry

if TYPE_CHECKING:
    from jarvis.intelligence.registry import ModelRegistry


_MANAGED_PREFIXES: dict[str, ResourceKind] = {
    "model/": ResourceKind.MODEL,
    "agent/": ResourceKind.AGENT,
    "capability/": ResourceKind.CAPABILITY,
    "tool/": ResourceKind.TOOL,
    "brick/": ResourceKind.OTHER,
}


def _model_descriptors(registry: ModelRegistry) -> list[ResourceDescriptor]:
    return [
        ResourceDescriptor(
            id=f"model/{model.id}",
            kind=ResourceKind.MODEL,
            name=model.name,
            description=model.description,
            capabilities=tuple(capability.value for capability in model.capabilities),
            metadata={
                "provider": model.provider,
                "model_type": model.model_type.value,
                "catalog_source": "model_registry",
            },
        )
        for model in registry.list()
    ]


def _agent_descriptors(registry: AgentRegistry) -> list[ResourceDescriptor]:
    return [
        ResourceDescriptor(
            id=f"agent/{agent.id}",
            kind=ResourceKind.AGENT,
            name=agent.name,
            description=agent.description,
            capabilities=tuple(agent.capabilities),
            metadata={
                "role": agent.role,
                "catalog_source": "agent_registry",
            },
        )
        for agent in registry.list_agents()
    ]


def _capability_descriptors(registry: CapabilityRegistry) -> list[ResourceDescriptor]:
    return [
        ResourceDescriptor(
            id=f"capability/{capability.id}",
            kind=ResourceKind.CAPABILITY,
            name=capability.name,
            description=capability.description,
            metadata={
                "risk_level": capability.risk_level,
                "permission_action": capability.permission_action,
                "catalog_source": "capability_registry",
            },
        )
        for capability in registry.list_capabilities()
    ]


def _tool_descriptors(registry: ToolRegistry) -> list[ResourceDescriptor]:
    return [
        ResourceDescriptor(
            id=f"tool/{tool.id}",
            kind=ResourceKind.TOOL,
            name=tool.name,
            description=tool.description,
            capabilities=tuple(tool.capabilities),
            constraints={
                "risk_level": tool.configuration.get("risk_level", "unknown"),
            },
            metadata={
                "permission_action": tool.configuration.get("permission_action", "execute"),
                "catalog_source": "tool_registry",
            },
            enabled=tool.enabled,
        )
        for tool in registry.list_tools()
    ]


def _brick_descriptors(registry: SpecializedBrickRegistry) -> list[ResourceDescriptor]:
    return [
        ResourceDescriptor(
            id=f"brick/{brick.id}",
            kind=ResourceKind.OTHER,
            name=brick.name,
            description=brick.description,
            capabilities=tuple(brick.capabilities),
            metadata={
                "family": brick.family,
                "version": brick.version,
                "catalog_source": "specialized_brick_registry",
            },
        )
        for brick in registry.list_bricks()
    ]


def synchronize_resource_catalog(
    catalog: ResourceCatalog,
    *,
    models: ModelRegistry | None = None,
    agents: AgentRegistry | None = None,
    capabilities: CapabilityRegistry | None = None,
    tools: ToolRegistry | None = None,
    bricks: SpecializedBrickRegistry | None = None,
) -> ResourceCatalog:
    """Reconcile selected specialized registries into a shared generic catalog.

    Only domains whose registry argument is supplied are synchronized. Passing
    an empty registry removes that domain's previously synchronized entries;
    passing None leaves that domain untouched. IDs are namespaced to avoid
    collisions between independent registries.

    The function replaces only entries in the managed namespace(s) it owns.
    Other catalog entries (for example files, services or environment records)
    are preserved. Raw configuration, endpoints, credentials and secret
    references are deliberately excluded from descriptors.
    """
    descriptors: list[ResourceDescriptor] = []
    managed_prefixes: list[str] = []

    if models is not None:
        descriptors.extend(_model_descriptors(models))
        managed_prefixes.append("model/")
    if agents is not None:
        descriptors.extend(_agent_descriptors(agents))
        managed_prefixes.append("agent/")
    if capabilities is not None:
        descriptors.extend(_capability_descriptors(capabilities))
        managed_prefixes.append("capability/")
    if tools is not None:
        descriptors.extend(_tool_descriptors(tools))
        managed_prefixes.append("tool/")
    if bricks is not None:
        descriptors.extend(_brick_descriptors(bricks))
        managed_prefixes.append("brick/")

    desired_ids = [descriptor.id for descriptor in descriptors]
    if len(desired_ids) != len(set(desired_ids)):
        raise ValueError("Les registres fournissent des identifiants de ressources dupliqués.")

    # Validate all descriptors before mutating the destination catalog.
    for descriptor in descriptors:
        if not any(descriptor.id.startswith(prefix) for prefix in managed_prefixes):
            raise ValueError(f"Identifiant hors espace géré : {descriptor.id!r}.")

    for existing in catalog.list():
        if any(existing.id.startswith(prefix) for prefix in managed_prefixes):
            catalog.unregister(existing.id)
    for descriptor in descriptors:
        catalog.register(descriptor)

    return catalog


__all__ = ["synchronize_resource_catalog"]
