"""Declarative tool model for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Tool:
    """Declarative description of a reusable, discoverable JARVIS tool."""

    id: str
    name: str
    description: str = ""
    configuration: dict[str, object] = field(default_factory=dict)
    capabilities: tuple[str, ...] = ()
    input_schema: dict[str, object] = field(default_factory=dict)
    output_schema: dict[str, object] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")
        self.capabilities = tuple(
            value.strip() for value in self.capabilities
            if isinstance(value, str) and value.strip()
        )
