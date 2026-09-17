"""Declarative model for specialized JARVIS Enterprise bricks."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SpecializedBrick:
    """Declarative description of an external or internal specialized brick.

    The model describes a brick without executing it or granting it permissions.
    Runtime integration, authorization and lifecycle remain responsibilities of
    the existing JARVIS layers.
    """

    id: str
    name: str
    family: str
    description: str = ""
    source: str = ""
    version: str = ""
    capabilities: list[str] = field(default_factory=list)
    requirements: dict[str, object] = field(default_factory=dict)
    configuration: dict[str, object] = field(default_factory=dict)
