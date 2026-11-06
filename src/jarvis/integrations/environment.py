"""Default, deny-by-default tool environment for JARVIS Enterprise."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import (
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
    SecurityController,
    ToolRegistry,
    Tool,
)

from .filesystem import FileSystemIntegration
from .github import GitHubIntegration
from .system import SystemIntegration
from .tool_boundary import ToolIntegrationBoundary, build_default_tool_registry
from .web import WebIntegration


@dataclass
class ToolEnvironment:
    """Configured integration boundary and catalog without granting permissions."""

    registry: ToolRegistry
    security: SecurityController
    boundary: ToolIntegrationBoundary
    catalog: ResourceCatalog

    def install_tool(self, tool: Tool, adapter: object) -> ResourceDescriptor:
        """Register a provider-neutral tool adapter without granting permissions."""
        if getattr(adapter, "tool_id", None) != tool.id:
            raise ValueError("adapter.tool_id must match tool.id")
        self.registry.register(tool)
        try:
            self.boundary.register_adapter(adapter)
            descriptor = ResourceDescriptor(
                id=tool.id,
                kind=ResourceKind.TOOL,
                name=tool.name,
                description=tool.description,
                capabilities=tool.capabilities,
                constraints={"risk_level": tool.configuration.get("risk_level", "unknown")},
                metadata={"permission_action": tool.configuration.get("permission_action", "execute")},
                enabled=tool.enabled,
            )
            self.catalog.register(descriptor)
            return descriptor
        except Exception:
            self.boundary.unregister_adapter(tool.id) if self.boundary.has_adapter(tool.id) else None
            self.registry.unregister(tool.id)
            raise


def build_tool_environment(
    *,
    filesystem_root: str | Path,
    allow_filesystem_write: bool = False,
    github_allowed_repositories: set[str] | list[str] | None = None,
    web_allowed_hosts: set[str] | list[str] | None = None,
    github_token: str | None = None,
    security_controller: SecurityController | None = None,
) -> ToolEnvironment:
    """Build the safe initial tool set and its generic resource descriptors.

    The factory registers adapters but never grants execution permissions.
    Callers must authorize each subject explicitly through the security layer.
    The catalog mirrors the initial tool registry so resource discovery can
    operate through the generic resource contract without replacing the
    specialized registry as the authoritative store.
    """

    registry = build_default_tool_registry()
    security = security_controller if security_controller is not None else SecurityController()
    boundary = ToolIntegrationBoundary(registry, security)

    boundary.register_adapter(
        _FileToolAdapter(FileSystemIntegration(filesystem_root, allow_write=allow_filesystem_write))
    )
    boundary.register_adapter(
        WebIntegration(allowed_hosts=web_allowed_hosts or set())
    )
    boundary.register_adapter(
        GitHubIntegration(
            token=github_token if github_token is not None else os.getenv("JARVIS_GITHUB_TOKEN"),
            allowed_repositories=github_allowed_repositories,
        )
    )
    boundary.register_adapter(SystemIntegration())

    catalog = ResourceCatalog(
        ResourceDescriptor(
            id=tool.id,
            kind=ResourceKind.TOOL,
            name=tool.name,
            description=tool.description,
            capabilities=tool.capabilities,
            constraints={"risk_level": tool.configuration.get("risk_level", "unknown")},
            metadata={"permission_action": tool.configuration.get("permission_action", "execute")},
            enabled=tool.enabled,
        )
        for tool in registry.list_tools()
    )
    return ToolEnvironment(registry, security, boundary, catalog)


class _FileToolAdapter:
    tool_id = "file_read"

    def __init__(self, integration: FileSystemIntegration) -> None:
        self.integration = integration

    def execute(self, payload=None):
        if not isinstance(payload, dict) or not isinstance(payload.get("path"), str):
            raise TypeError("file_read payload must contain a path")
        return {"content": self.integration.read_text(payload["path"])}
