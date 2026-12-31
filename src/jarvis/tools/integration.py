"""Canonical security-checked execution boundary for external tools."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from jarvis.core import (
    ExecutionErrorKind,
    ExecutionResult,
    ExecutionStatus,
    SecurityController,
    ToolRegistry,
)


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
    """Canonical tool boundary with backward-compatible raw execution."""

    registry: ToolRegistry
    security: SecurityController

    def __post_init__(self) -> None:
        self._adapters: dict[str, ToolAdapter] = {}

    def register_adapter(self, adapter: ToolAdapter) -> None:
        tool_id = getattr(adapter, "tool_id", None)
        execute = getattr(adapter, "execute", None)
        if not isinstance(tool_id, str) or not tool_id.strip() or not callable(execute):
            raise TypeError("adapter must expose a non-empty tool_id and a callable execute(payload)")
        self.registry.get(tool_id)
        if tool_id in self._adapters:
            raise ValueError(f"Un adaptateur existe déjà pour l'outil '{tool_id}'.")
        self._adapters[tool_id] = adapter

    def unregister_adapter(self, tool_id: str) -> ToolAdapter:
        return self._adapters.pop(tool_id)

    def has_adapter(self, tool_id: str) -> bool:
        self.registry.get(tool_id)
        return tool_id in self._adapters

    def can_execute(
        self, subject_id: str, tool_id: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> bool:
        tool = self.registry.get(tool_id)
        resource = str(tool.configuration.get("permission_resource", f"tool:{tool_id}"))
        action = str(tool.configuration.get("permission_action", "execute"))
        return bool(
            tool.enabled
            and tool_id in self._adapters
            and self.security.is_allowed(
                subject_id, action, resource, subject_type=subject_type, scope=scope
            )
        )

    def execute(
        self, subject_id: str, tool_id: str, payload: Any = None, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> Any:
        tool = self.registry.get(tool_id)
        resource = str(tool.configuration.get("permission_resource", f"tool:{tool_id}"))
        action = str(tool.configuration.get("permission_action", "execute"))
        self.security.authorize(
            subject_id, action, resource, subject_type=subject_type, scope=scope
        )
        if not tool.enabled:
            raise ToolIntegrationError(f"L'outil '{tool_id}' est désactivé.")

        try:
            adapter = self._adapters[tool_id]
        except KeyError as exc:
            raise ToolIntegrationError(
                f"Aucune implémentation n'est enregistrée pour l'outil '{tool_id}'."
            ) from exc
        return adapter.execute(payload)

    def execute_result(self, subject_id: str, tool_id: str, payload: Any = None) -> ExecutionResult:
        """Execute a tool and normalize its outcome without hiding authorization failures."""
        try:
            value = self.execute(subject_id, tool_id, payload)
            return ExecutionResult.success(tool_id, value)
        except PermissionError as exc:
            return ExecutionResult.failure(
                tool_id,
                ExecutionErrorKind.PERMISSION,
                str(exc),
                status=ExecutionStatus.DENIED,
            )
        except ToolIntegrationError as exc:
            return ExecutionResult.failure(tool_id, ExecutionErrorKind.UNAVAILABLE, str(exc))
        except KeyError as exc:
            return ExecutionResult.failure(tool_id, ExecutionErrorKind.NOT_FOUND, str(exc))
        except TimeoutError as exc:
            return ExecutionResult.failure(tool_id, ExecutionErrorKind.TIMEOUT, str(exc))
        except Exception as exc:
            return ExecutionResult.failure(tool_id, ExecutionErrorKind.EXECUTION, str(exc))


def bind_tool_handler(
    integration: ToolIntegration,
    tool_id: str,
) -> Callable[[Any], Any]:
    """Create a capability handler that delegates to the canonical tool boundary."""

    integration.registry.get(tool_id)

    def handler(payload: Any = None) -> Any:
        subject_id = None
        if isinstance(payload, dict):
            subject_id = payload.get("subject_id")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise PermissionError("subject_id est requis pour l'exécution d'un outil.")
        tool_payload = payload.get("tool_payload") if isinstance(payload, dict) else payload
        return integration.execute(
            subject_id, tool_id, tool_payload,
            subject_type=payload.get("subject_type", "principal"),
            scope=payload.get("scope", "global"),
        )

    return handler
