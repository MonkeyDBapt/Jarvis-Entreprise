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
    Tool,
    ToolRegistry,
    load_custom_tool_definitions,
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
        """Register a reviewed adapter and its descriptor without granting access."""
        if getattr(adapter, "tool_id", None) != tool.id:
            raise ValueError("adapter.tool_id must match tool.id")
        if self.registry.contains(tool.id):
            raise ValueError(f"L'outil '{tool.id}' est déjà enregistré.")
        if self.catalog.contains(tool.id):
            raise ValueError(f"La ressource '{tool.id}' est déjà enregistrée.")

        tool_registered = False
        adapter_registered = False
        descriptor_registered = False
        try:
            self.registry.register(tool)
            tool_registered = True
            self.boundary.register_adapter(adapter)
            adapter_registered = True
            descriptor = ResourceDescriptor(
                id=tool.id,
                kind=ResourceKind.TOOL,
                name=tool.name,
                description=tool.description,
                capabilities=tool.capabilities,
                constraints={"risk_level": tool.configuration.get("risk_level", "unknown")},
                metadata={
                    "permission_action": tool.configuration.get("permission_action", "execute")
                },
                enabled=tool.enabled,
            )
            self.catalog.register(descriptor)
            descriptor_registered = True
            return descriptor
        except Exception:
            if descriptor_registered:
                self.catalog.unregister(tool.id)
            if adapter_registered:
                self.boundary.unregister_adapter(tool.id)
            if tool_registered:
                self.registry.unregister(tool.id)
            raise


def build_tool_environment(
    *,
    filesystem_root: str | Path,
    allow_filesystem_write: bool = False,
    github_allowed_repositories: set[str] | list[str] | None = None,
    web_allowed_hosts: set[str] | list[str] | None = None,
    github_token: str | None = None,
    custom_tools_path: str | Path | None = None,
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

    adapters_by_type = {
        "file_read": _FileToolAdapter(
            FileSystemIntegration(filesystem_root, allow_write=allow_filesystem_write)
        ),
        "http_get": WebIntegration(allowed_hosts=web_allowed_hosts or set()),
        "github_read": GitHubIntegration(
            token=github_token if github_token is not None else os.getenv("JARVIS_GITHUB_TOKEN"),
            allowed_repositories=github_allowed_repositories,
        ),
        "system_info": SystemIntegration(),
    }
    for adapter in adapters_by_type.values():
        boundary.register_adapter(adapter)

    # Custom manifests may alias only these existing, sandboxed adapters.
    # The custom tool still requires its own explicit permission; it cannot
    # define code, commands, credentials, endpoints, or broaden adapter policy.
    for tool in load_custom_tool_definitions(custom_tools_path):
        registry.register(tool)
        adapter_type = str(tool.configuration["adapter_type"])
        boundary.register_adapter(_AliasedToolAdapter(tool.id, adapters_by_type[adapter_type]))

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



class _AliasedToolAdapter:
    """Expose one approved adapter under a custom tool ID without changing its policy."""

    def __init__(self, tool_id: str, delegate) -> None:
        self.tool_id = tool_id
        self._delegate = delegate

    def execute(self, payload=None):
        return self._delegate.execute(payload)
