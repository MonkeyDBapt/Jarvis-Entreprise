"""Generic resource contracts for JARVIS Enterprise.

Specialized registries (models, agents, capabilities, tools, etc.) remain the
authoritative stores for their own domains. This module provides the common
metadata contract used when the decision layer needs to reason about resources
without knowing their concrete implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Mapping


class ResourceKind(str, Enum):
    MODEL = "model"
    AGENT = "agent"
    CAPABILITY = "capability"
    TOOL = "tool"
    SERVICE = "service"
    FILE = "file"
    MEMORY = "memory"
    INTERNET = "internet"
    ENVIRONMENT = "environment"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class ResourceDescriptor:
    """Provider-neutral metadata for one selectable JARVIS resource."""

    id: str
    kind: ResourceKind
    name: str
    description: str = ""
    capabilities: tuple[str, ...] = ()
    constraints: Mapping[str, object] = field(default_factory=dict)
    metadata: Mapping[str, object] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        for field_name in ("id", "name"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        object.__setattr__(
            self,
            "capabilities",
            tuple(str(value).strip() for value in self.capabilities if str(value).strip()),
        )


class ResourceCatalog:
    """Small generic catalog used for discovery across resource kinds."""

    def __init__(self, resources: Iterable[ResourceDescriptor] = ()) -> None:
        self._resources: dict[str, ResourceDescriptor] = {}
        for resource in resources:
            self.register(resource)

    def register(self, resource: ResourceDescriptor) -> None:
        if resource.id in self._resources:
            raise ValueError(f"La ressource '{resource.id}' est déjà enregistrée.")
        self._resources[resource.id] = resource

    def get(self, resource_id: str) -> ResourceDescriptor:
        return self._resources[resource_id]

    def contains(self, resource_id: str) -> bool:
        return resource_id in self._resources

    def unregister(self, resource_id: str) -> ResourceDescriptor:
        return self._resources.pop(resource_id)

    def list(self, *, kind: ResourceKind | None = None, enabled_only: bool = False) -> list[ResourceDescriptor]:
        return [
            resource
            for resource in self._resources.values()
            if (kind is None or resource.kind is kind)
            and (not enabled_only or resource.enabled)
        ]

    def find_capability(self, capability: str) -> list[ResourceDescriptor]:
        wanted = capability.strip()
        if not wanted:
            return []
        return [
            resource
            for resource in self._resources.values()
            if resource.enabled and wanted in resource.capabilities
        ]

    def __len__(self) -> int:
        return len(self._resources)
