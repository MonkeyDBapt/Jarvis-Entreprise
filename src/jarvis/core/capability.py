"""Declarative capability model for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Capability:
    """Declarative description of a capability an agent may provide."""

    id: str
    name: str
    description: str = ""
    configuration: dict[str, object] = field(default_factory=dict)
    risk_level: str = "low"
    permission_action: str = "execute"
    permission_resource: str | None = None
    requires_permission: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")
        if self.risk_level not in {"low", "medium", "high", "critical"}:
            raise ValueError("risk_level must be low, medium, high or critical")
        if not isinstance(self.permission_action, str) or not self.permission_action.strip():
            raise ValueError("permission_action must be a non-empty string")
        if not isinstance(self.requires_permission, bool):
            raise TypeError("requires_permission must be a boolean")
        if self.permission_resource is not None and (
            not isinstance(self.permission_resource, str) or not self.permission_resource.strip()
        ):
            raise ValueError("permission_resource must be a non-empty string or None")
