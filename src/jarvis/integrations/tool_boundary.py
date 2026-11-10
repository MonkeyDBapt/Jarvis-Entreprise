"""Compatibility facade for the canonical tool execution boundary."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis.core import SecurityController, Tool, ToolRegistry
from jarvis.tools.integration import ToolAdapter, ToolIntegration, ToolIntegrationError


DEFAULT_TOOL_DEFINITIONS = (
    Tool(
        id="file_read",
        name="File read",
        description="Read text from a configured filesystem sandbox.",
        capabilities=("file.read",),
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
        capabilities=("web.read",),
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
        capabilities=("github.read",),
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
        capabilities=("system.info",),
        configuration={
            "permission_action": "read",
            "permission_resource": "tool:system_info",
            "risk_level": "low",
        },
    ),
)


class ToolIntegrationBoundary(ToolIntegration):
    """Backward-compatible name for the canonical ToolIntegration."""

    pass


def build_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for definition in DEFAULT_TOOL_DEFINITIONS:
        registry.register(definition)
    return registry


def make_tool_capability_handler(
    boundary: ToolIntegrationBoundary,
    tool_id: str,
) -> Callable[[Any], Any]:
    """Return a capability handler delegating through the canonical boundary."""

    boundary.registry.get(tool_id)

    def handler(payload: Any = None) -> Any:
        if not isinstance(payload, dict):
            raise TypeError("tool capability payload must be an object")
        subject_id = payload.get("subject_id")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise PermissionError("subject_id is required for tool execution")
        return boundary.execute(
            subject_id,
            tool_id,
            payload.get("tool_payload"),
            subject_type=payload.get("subject_type", "principal"),
            scope=payload.get("scope", "global"),
        )

    return handler
