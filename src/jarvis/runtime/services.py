"""Process-scoped runtime services shared by request-scoped orchestrators."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from uuid import uuid4
from typing import TYPE_CHECKING

from jarvis.integrations import ToolEnvironment, build_tool_environment
from jarvis.missions import MissionManager, MissionStore
from .config import data_dir
from .hermes_adapter import HermesAdapter
from .registry import ServiceRegistry, ServiceStatus

if TYPE_CHECKING:
    from jarvis.orchestrator import JarvisOrchestrator


class RuntimeServiceContainer:
    """Own long-lived integration services while keeping workflows request-scoped.

    The container shares the tool boundary and its default-deny security
    controller across API requests. The central registry describes those
    existing services and their lifecycle; it never launches external services.
    Each request still receives a fresh JarvisOrchestrator and MAF workflow.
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
        self._mission_lock = threading.RLock()
        self._mission_store: MissionStore | None = None
        self._mission_manager: MissionManager | None = None
        self.instance_id = f"jarvis-runtime-{uuid4()}"
        self._closed = False

        self.service_registry = ServiceRegistry()
        self.service_registry.register(
            "tool_environment",
            instance=self.tool_environment,
            health_check=lambda environment: environment is self.tool_environment,
        )
        self.hermes_adapter = HermesAdapter()
        hermes_ready = bool(self.hermes_adapter.readiness()["ready"])
        self.service_registry.register(
            "hermes_runtime",
            instance=self.hermes_adapter,
            health_check=lambda adapter: bool(adapter.readiness()["ready"]),
            managed_externally=True,
            initial_status=(
                ServiceStatus.AVAILABLE if hermes_ready else ServiceStatus.UNAVAILABLE
            ),
        )
        self.service_registry.register(
            "mission_manager",
            factory=self._initialize_mission_manager,
            health_check=lambda manager: manager is self._mission_manager and not self._closed,
            stopper=self._close_mission_manager,
            dependencies=(),
        )

    def _initialize_mission_manager(self) -> MissionManager:
        """Open durable mission storage only when a caller explicitly needs it."""
        store = MissionStore(data_dir() / "missions.sqlite3")
        manager = MissionManager(store)
        try:
            manager.recover_expired_leases()
        except Exception:
            manager.close()
            raise
        self._mission_store = store
        self._mission_manager = manager
        return manager

    def _close_mission_manager(self, manager: MissionManager) -> None:
        manager.close()
        self._mission_manager = None
        self._mission_store = None

    @property
    def mission_manager(self) -> MissionManager:
        """Initialize the mission manager on first explicit use."""
        with self._mission_lock:
            if self._closed:
                raise RuntimeError("JARVIS runtime services are closed")
            return self.service_registry.initialize("mission_manager")

    def create_orchestrator(self) -> JarvisOrchestrator:
        """Create an isolated orchestrator bound to the shared tool security gate."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        # Import lazily: the orchestrator itself imports jarvis.runtime.HermesAdapter.
        from jarvis.orchestrator import JarvisOrchestrator

        return JarvisOrchestrator(
            runtime=self.hermes_adapter,
            security_controller=self.security_controller,
            mission_manager=self.mission_manager,
            runtime_instance_id=self.instance_id,
        )

    def close(self) -> None:
        """Stop registry-managed resources without launching or killing external services."""
        with self._mission_lock:
            if not self._closed:
                try:
                    self.service_registry.stop_all()
                finally:
                    self._mission_manager = None
                    self._mission_store = None
                    self._closed = True


__all__ = ["RuntimeServiceContainer"]
