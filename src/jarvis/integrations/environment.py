"""Default, deny-by-default tool environment for JARVIS Enterprise."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import SecurityController, ToolRegistry

from .filesystem import FileSystemIntegration
from .github import GitHubIntegration
from .system import SystemIntegration
from .tool_boundary import ToolIntegrationBoundary, build_default_tool_registry
from .web import WebIntegration


@dataclass
class ToolEnvironment:
    """Configured integration boundary without granting any permissions."""

    registry: ToolRegistry
    security: SecurityController
    boundary: ToolIntegrationBoundary


def build_tool_environment(
    *,
    filesystem_root: str | Path,
    allow_filesystem_write: bool = False,
    github_allowed_repositories: set[str] | list[str] | None = None,
    web_allowed_hosts: set[str] | list[str] | None = None,
    github_token: str | None = None,
) -> ToolEnvironment:
    """Build the safe initial tool set.

    The factory registers adapters but never grants execution permissions.
    Callers must authorize each subject explicitly through the security layer.
    """

    registry = build_default_tool_registry()
    security = SecurityController()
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

    return ToolEnvironment(registry, security, boundary)


class _FileToolAdapter:
    tool_id = "file_read"

    def __init__(self, integration: FileSystemIntegration) -> None:
        self.integration = integration

    def execute(self, payload=None):
        if not isinstance(payload, dict) or not isinstance(payload.get("path"), str):
            raise TypeError("file_read payload must contain a path")
        return {"content": self.integration.read_text(payload["path"])}
