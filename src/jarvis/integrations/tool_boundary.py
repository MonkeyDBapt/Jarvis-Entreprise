"""Security-controlled tool boundary for external integrations."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis.core import SecurityController, Tool, ToolRegistry


DEFAULT_TOOL_DEFINITIONS = (
    Tool(
        id="file_read",
        name="File read",
        description="Read text from a configured filesystem sandbox.",
        configuration={
            "permission_action": "read",
            "permission_resource": "tool:file_read",
            "risk_level": "medium",
        },
    ),
    Tool(
        id="http_get",
        name="HTTP GET",
        description="Read an HTTPS resource from an explicit host allowlist.",
        configuration={
            "permission_action": "read",
            "permission_resource": "tool:http_get",
            "risk_level": "medium",
        },
    ),
    Tool(
        id="github_read",
        name="GitHub read",
        description="Read public GitHub repository metadata and file contents.",
        configuration={
            "permission_action": "read",
            "permission_resource": "tool:github_read",
            "risk_level": "medium",
        },
    ),
    Tool(
        id="system_info",
        name="System information",
        description="Read bounded host information without modifying the system.",
        configuration={
            "permission_action": "read",
            "permission_resource": "tool:system_info",
            "risk_level": "low",
        },
    ),
)


class ToolIntegrationBoundary:
    """Bind tool definitions to adapters and require explicit permissions."""

    def __init__(self, registry: ToolRegistry, security: SecurityController) -> None:
        self.registry = registry
        self.security = security
        self._adapters: dict[str, Any] = {}

    def register_adapter(self, adapter: Any) -> None:
        tool_id = getattr(adapter, "tool_id", None)
        if not isinstance(tool_id, str):
            raise TypeError("tool adapter must expose a string tool_id")
        self.registry.get(tool_id)
        if tool_id in self._adapters:
            raise ValueError(f"an adapter already exists for '{tool_id}'")
        self._adapters[tool_id] = adapter

    def has_adapter(self, tool_id: str) -> bool:
        """Return whether a registered tool has a concrete adapter."""
        self.registry.get(tool_id)
        return tool_id in self._adapters

    def execute(self, subject_id: str, tool_id: str, payload: Any = None) -> Any:
        tool = self.registry.get(tool_id)
        action = str(tool.configuration.get("permission_action", "execute"))
        resource = str(tool.configuration.get("permission_resource", f"tool:{tool_id}"))
        self.security.authorize(subject_id, action, resource)
        try:
            adapter = self._adapters[tool_id]
        except KeyError as exc:
            raise LookupError(f"no adapter registered for '{tool_id}'") from exc
        return adapter.execute(payload)

    def can_execute(self, subject_id: str, tool_id: str) -> bool:
        tool = self.registry.get(tool_id)
        action = str(tool.configuration.get("permission_action", "execute"))
        resource = str(tool.configuration.get("permission_resource", f"tool:{tool_id}"))
        return self.security.is_allowed(subject_id, action, resource) and tool_id in self._adapters


def build_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for definition in DEFAULT_TOOL_DEFINITIONS:
        registry.register(definition)
    return registry


def make_tool_capability_handler(
    boundary: ToolIntegrationBoundary,
    tool_id: str,
) -> Callable[[Any], Any]:
    """Return a capability handler that delegates through the protected tool boundary."""

    boundary.registry.get(tool_id)

    def handler(payload: Any = None) -> Any:
        if not isinstance(payload, dict):
            raise TypeError("tool capability payload must be an object")
        subject_id = payload.get("subject_id")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise PermissionError("subject_id is required for tool execution")
        return boundary.execute(subject_id, tool_id, payload.get("tool_payload"))

    return handler
