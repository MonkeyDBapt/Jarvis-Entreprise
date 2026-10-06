"""Central resource inventory for JARVIS Enterprise."""

from __future__ import annotations

from collections.abc import Iterable

from .resource import Resource, ResourceLocation, ResourceStatus, ResourceType


class ResourceRegistry:
    """Facade over the specialized registries plus generic service/memory resources.

    The registry does not own or replace domain registries. It provides one
    provider-independent inventory that can be queried by the orchestration
    layer.
    """

    def __init__(self) -> None:
        self._resources: dict[str, Resource] = {}

    def register(self, resource: Resource) -> None:
        if resource.id in self._resources:
            raise ValueError(f"La ressource '{resource.id}' est déjà enregistrée.")
        self._resources[resource.id] = resource

    def register_or_replace(self, resource: Resource) -> None:
        self._resources[resource.id] = resource

    def unregister(self, resource_id: str) -> Resource:
        return self._resources.pop(resource_id)

    def get(self, resource_id: str) -> Resource:
        return self._resources[resource_id]

    def contains(self, resource_id: str) -> bool:
        return resource_id in self._resources

    def list(self) -> tuple[Resource, ...]:
        return tuple(self._resources.values())

    def list_by_type(self, resource_type: ResourceType) -> tuple[Resource, ...]:
        return tuple(resource for resource in self._resources.values() if resource.type is resource_type)

    def find(self, *, resource_type: ResourceType | None = None, status=None,
             location=None, capability: str | None = None) -> tuple[Resource, ...]:
        resources: Iterable[Resource] = self._resources.values()
        if resource_type is not None:
            resources = (r for r in resources if r.type is resource_type)
        if status is not None:
            resources = (r for r in resources if r.status is status)
        if location is not None:
            resources = (r for r in resources if r.location is location)
        if capability is not None:
            resources = (r for r in resources if r.supports(capability))
        return tuple(resources)

    def sync_registry(self, registry, resource_type: ResourceType, *,
                      status=None, location=None) -> tuple[Resource, ...]:
        """Mirror declarative entries from one specialized registry.

        Existing domain registries remain the source of truth; this method only
        updates the central inventory representation.
        """
        if hasattr(registry, "list"):
            entries = registry.list()
        elif resource_type is ResourceType.AGENT and hasattr(registry, "list_agents"):
            entries = registry.list_agents()
        elif resource_type is ResourceType.CAPABILITY and hasattr(registry, "list_capabilities"):
            entries = registry.list_capabilities()
        elif resource_type is ResourceType.TOOL and hasattr(registry, "list_tools"):
            entries = registry.list_tools()
        elif hasattr(registry, "list_bricks"):
            entries = registry.list_bricks()
        else:
            raise TypeError("Le registre spécialisé ne fournit pas de méthode de liste connue.")

        mirrored = []
        for entry in entries:
            capabilities = tuple(str(value) for value in getattr(entry, "capabilities", ()))
            configuration = getattr(entry, "configuration", {})
            description = str(getattr(entry, "description", ""))
            name = str(getattr(entry, "name", getattr(entry, "id", "")))
            version = getattr(entry, "version", None)
            resource = Resource(
                id=str(entry.id),
                type=resource_type,
                name=name,
                description=description,
                capabilities=capabilities,
                status=status if status is not None else self._infer_status(entry),
                location=location if location is not None else ResourceLocation.UNKNOWN,
                version=version,
                configuration=configuration if isinstance(configuration, dict) else {},
                metadata={"source_registry": type(registry).__name__},
            )
            self.register_or_replace(resource)
            mirrored.append(resource)
        return tuple(mirrored)

    @staticmethod
    def _infer_status(entry) -> object:
        status = getattr(entry, "status", None)
        if status is not None:
            return status
        return ResourceStatus.AVAILABLE


from .resource import ResourceStatus, ResourceLocation


__all__ = ["ResourceRegistry"]
