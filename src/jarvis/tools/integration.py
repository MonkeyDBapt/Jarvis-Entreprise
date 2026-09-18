"""Execution boundary for external tools.

Tools are resources used by capabilities. This module deliberately does not
create a second route around CapabilityExecutor: it only supplies adapters and
a security-checked tool boundary that capability handlers can call.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from jarvis.core import SecurityController, Tool, ToolRegistry


class ToolIntegrationError(RuntimeError):
    """Raised when a tool integration cannot execute safely."""


@runtime_checkable
class ToolAdapter(Protocol):
    """Stable adapter contract for one executable tool."""

    @property
    def tool_id(self) -> str:
        ...

    def execute(self, payload: Any = None) -> Any:
        ...


@dataclass
class ToolIntegration:
    """Bind declarative tools to adapters and enforce explicit permissions."""

    registry: ToolRegistry
    security: SecurityController

    def __post_init__(self) -> None:
        self._adapters: dict[str, ToolAdapter] = {}

    def register_adapter(self, adapter: ToolAdapter) -> None:
        self.registry.get(adapter.tool_id)
        if adapter.tool_id in self._adapters:
            raise ValueError(f"Un adaptateur existe déjà pour l'outil '{adapter.tool_id}'.")
        self._adapters[adapter.tool_id] = adapter

    def unregister_adapter(self, tool_id: str) -> ToolAdapter:
        return self._adapters.pop(tool_id)

    def has_adapter(self, tool_id: str) -> bool:
        self.registry.get(tool_id)
        return tool_id in self._adapters

    def execute(self, subject_id: str, tool_id: str, payload: Any = None) -> Any:
        tool = self.registry.get(tool_id)
        resource = str(tool.configuration.get("permission_resource", f"tool:{tool_id}"))
        action = str(tool.configuration.get("permission_action", "execute"))
        self.security.authorize(subject_id, action, resource)

        try:
            adapter = self._adapters[tool_id]
        except KeyError as exc:
            raise ToolIntegrationError(
                f"Aucune implémentation n'est enregistrée pour l'outil '{tool_id}'."
            ) from exc

        return adapter.execute(payload)


def bind_tool_handler(
    integration: ToolIntegration,
    tool_id: str,
) -> Callable[[Any], Any]:
    """Create a capability handler that delegates to one protected tool."""

    integration.registry.get(tool_id)

    def handler(payload: Any = None) -> Any:
        subject_id = None
        if isinstance(payload, dict):
            subject_id = payload.get("subject_id")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise PermissionError("subject_id est requis pour l'exécution d'un outil.")
        tool_payload = payload.get("tool_payload") if isinstance(payload, dict) else payload
        return integration.execute(subject_id, tool_id, tool_payload)

    return handler
