"""Generic resource contracts for the JARVIS resource inventory."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping


class ResourceType(str, Enum):
    MODEL = "model"
    AGENT = "agent"
    CAPABILITY = "capability"
    TOOL = "tool"
    SERVICE = "service"
    MEMORY = "memory"
    OTHER = "other"


class ResourceStatus(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


class ResourceLocation(str, Enum):
    LOCAL = "local"
    REMOTE = "remote"
    HYBRID = "hybrid"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Resource:
    """Provider-independent description of a resource known by JARVIS."""

    id: str
    type: ResourceType
    name: str
    description: str = ""
    capabilities: tuple[str, ...] = ()
    status: ResourceStatus = ResourceStatus.UNKNOWN
    location: ResourceLocation = ResourceLocation.UNKNOWN
    version: str | None = None
    configuration: Mapping[str, object] = field(default_factory=dict)
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant de la ressource ne peut pas être vide.")
        if not self.name.strip():
            raise ValueError("Le nom de la ressource ne peut pas être vide.")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("Les capacités d'une ressource ne peuvent pas être dupliquées.")

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities


__all__ = ["Resource", "ResourceLocation", "ResourceStatus", "ResourceType"]
