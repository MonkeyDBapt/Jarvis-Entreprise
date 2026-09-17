"""Declarative interface model for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StrEnum(str, Enum):
    """Python-version-neutral string enum compatible with Python 3.10+."""


class InterfaceKind(StrEnum):
    """Supported interface categories at the architectural model level."""

    CLI = "cli"
    API = "api"
    WEB = "web"
    VOICE = "voice"
    MESSAGING = "messaging"
    DESKTOP = "desktop"
    MOBILE = "mobile"
    INTERNAL = "internal"
    OTHER = "other"


class InterfaceDirection(StrEnum):
    """Direction of interaction supported by an interface."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"
    BIDIRECTIONAL = "bidirectional"


@dataclass(slots=True)
class Interface:
    """Declarative description of a JARVIS interaction interface.

    The model describes what an interface is, without implementing its
    transport, presentation, authentication, or execution behavior.
    """

    id: str
    name: str
    kind: InterfaceKind = InterfaceKind.OTHER
    direction: InterfaceDirection = InterfaceDirection.BIDIRECTIONAL
    description: str | None = None
    enabled: bool = True
    configuration: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("Interface id must not be empty")
        if not self.name.strip():
            raise ValueError("Interface name must not be empty")
