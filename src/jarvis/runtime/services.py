"""Process-scoped runtime services shared by request-scoped orchestrators."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4
from typing import TYPE_CHECKING

from jarvis.integrations import ToolEnvironment, build_tool_environment
from jarvis.missions import MissionManager, MissionStore
from .config import data_dir

if TYPE_CHECKING:
    from jarvis.orchestrator import JarvisOrchestrator


class RuntimeServiceContainer:
    """Own long-lived integration services while keeping workflows request-scoped.

    The container shares the tool boundary and its default-deny security
    controller across API requests. Each request still receives a fresh
    JarvisOrchestrator and MAF workflow, avoiding concurrent workflow reuse.
    """

    def __init__(
        self,
        *,
        workspace: str | Path | None = None,
        allowed_hosts: set[str] | None = None,
        allowed_repositories: set[str] | None = None,
    ) -> None:
        resolved_workspace = workspace or os.getenv(
            "JARVIS_WORKSPACE", str(data_dir() / "workspace")
        )
        if allowed_hosts is None:
            allowed_hosts = {
                item.strip().lower()
                for item in os.getenv("JARVIS_TOOL_ALLOWED_HOSTS", "").split(",")
                if item.strip()
            }
        if allowed_repositories is None:
            allowed_repositories = {
                item.strip()
                for item in os.getenv("JARVIS_TOOL_ALLOWED_GITHUB_REPOSITORIES", "").split(",")
                if item.strip()
            }
        self.tool_environment: ToolEnvironment = build_tool_environment(
            filesystem_root=resolved_workspace,
            web_allowed_hosts=allowed_hosts,
            github_allowed_repositories=allowed_repositories,
        )
        self.security_controller = self.tool_environment.security
        self.mission_store = MissionStore(data_dir() / "missions.sqlite3")
        self.mission_manager = MissionManager(self.mission_store)
        self.mission_manager.recover_expired_leases()
        self.instance_id = f"jarvis-runtime-{uuid4()}"
        self._closed = False

    def create_orchestrator(self) -> JarvisOrchestrator:
        """Create an isolated orchestrator bound to the shared tool security gate."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        # Import lazily: the orchestrator itself imports jarvis.runtime.HermesAdapter.
        from jarvis.orchestrator import JarvisOrchestrator

        return JarvisOrchestrator(
            security_controller=self.security_controller,
            mission_manager=self.mission_manager,
            runtime_instance_id=self.instance_id,
        )

    def close(self) -> None:
        """Mark the container unavailable; adapters own no persistent open handles."""
        if not self._closed:
            self.mission_manager.close()
            self._closed = True


__all__ = ["RuntimeServiceContainer"]
