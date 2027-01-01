"""Process-scoped runtime services shared by request-scoped orchestrators."""

from __future__ import annotations

import json
import os
import secrets
import threading
from pathlib import Path
from uuid import uuid4
from typing import TYPE_CHECKING

from jarvis.integrations import ToolEnvironment, build_tool_environment
from jarvis.core import SecurityController, SecurityStore
from jarvis.observability import SQLiteAuditRecorder
from jarvis.missions import MissionManager, MissionStore
from jarvis.skills import SkillService
from .config import data_dir


def _load_or_create_owner_approval_token(path: Path) -> str:
    """Load or create the local owner proof, using DPAPI on Windows."""
    from jarvis.skills.secret_file import load_secret, save_secret

    path.parent.mkdir(parents=True, exist_ok=True)

    def read_existing() -> str | None:
        stored = load_secret(path)
        if stored is not None:
            token = stored.get("token")
            if isinstance(token, str) and token.strip():
                return token.strip()

        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

        token = raw.strip()
        if not token:
            raise RuntimeError("Owner approval token file is empty.")

        # A DPAPI envelope that cannot be decrypted must fail closed. Treating
        # its JSON as a legacy token would silently replace the security authority.
        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError:
            envelope = None
        if isinstance(envelope, dict) and envelope.get("kind") in {"dpapi", "plain"}:
            raise RuntimeError(
                "Owner approval token cannot be read in this Windows user context."
            )

        if os.name == "nt":
            save_secret(path, {"token": token})
        elif os.name == "posix":
            os.chmod(path, 0o600)
        return token

    existing = read_existing()
    if existing is not None:
        return existing

    token = secrets.token_urlsafe(32)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        existing = read_existing()
        if existing is None:
            raise RuntimeError("Owner approval token file could not be initialized.")
        return existing

    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(token + "\n")
        stream.flush()
        os.fsync(stream.fileno())

    if os.name == "nt":
        save_secret(path, {"token": token})
    elif os.name == "posix":
        os.chmod(path, 0o600)
    return token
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
        runtime_data = data_dir()
        self.audit_recorder = SQLiteAuditRecorder(runtime_data / "audit.sqlite3")
        self.security_store = SecurityStore(runtime_data / "permissions.sqlite3")
        owner_approval_token = _load_or_create_owner_approval_token(
            runtime_data / "owner-approval.token"
        )
        self.security_controller = SecurityController(
            store=self.security_store,
            audit_recorder=self.audit_recorder,
            approval_token=owner_approval_token,
        )
        del owner_approval_token
        self.tool_environment: ToolEnvironment = build_tool_environment(
            filesystem_root=resolved_workspace,
            web_allowed_hosts=allowed_hosts,
            github_allowed_repositories=allowed_repositories,
            security_controller=self.security_controller,
        )
        self._mission_lock = threading.RLock()
        self._mission_store: MissionStore | None = None
        self._mission_manager: MissionManager | None = None
        self.instance_id = f"jarvis-runtime-{uuid4()}"
        self._closed = False

        self.service_registry = ServiceRegistry()
        self.service_registry.register(
            "security_store",
            instance=self.security_store,
            health_check=lambda store: store is self.security_store,
        )
        self.service_registry.register(
            "audit_recorder",
            instance=self.audit_recorder,
            health_check=lambda recorder: recorder is self.audit_recorder,
        )
        self.service_registry.register(
            "tool_environment",
            instance=self.tool_environment,
            health_check=lambda environment: environment is self.tool_environment,
        )
        self.hermes_adapter = HermesAdapter()
        self.skills = SkillService(
            runtime_data, self.security_controller, self.audit_recorder,
            # Unknown until the first answer: assume the small model of a modest PC.
            small_model=lambda: self.hermes_adapter.light_profile is not False,
        )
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

    def decide_approval(
        self, request_id: str, *, approve: bool, grant_mode: str = "once",
        duration_seconds: int = 3600, decision_reason: str | None = None,
    ) -> dict[str, object]:
        """Apply an owner decision without ever returning the owner token to a client."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        token = _load_or_create_owner_approval_token(data_dir() / "owner-approval.token")
        return self.security_controller.decide_approval(
            request_id,
            approval_token=token,
            approve=approve,
            grant_mode=grant_mode,
            duration_seconds=duration_seconds,
            decision_reason=decision_reason,
        )

    def grant_permission(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        expires_in_seconds: int | None = None,
    ) -> None:
        """Create an explicit grant using the local owner proof kept server-side."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        token = _load_or_create_owner_approval_token(data_dir() / "owner-approval.token")
        self.security_controller.allow(
            subject_id, action, resource,
            subject_type=subject_type, scope=scope,
            expires_in_seconds=expires_in_seconds,
            owner_token=token,
        )

    def revoke_permission(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> None:
        """Revoke an exact grant using the local owner proof kept server-side."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        token = _load_or_create_owner_approval_token(data_dir() / "owner-approval.token")
        self.security_controller.revoke(
            subject_id, action, resource,
            subject_type=subject_type, scope=scope,
            owner_token=token,
        )

    def create_orchestrator(self) -> JarvisOrchestrator:
        """Create an isolated orchestrator bound to the shared tool security gate."""
        if self._closed:
            raise RuntimeError("JARVIS runtime services are closed")
        # Import lazily: the orchestrator itself imports jarvis.runtime.HermesAdapter.
        from jarvis.orchestrator import JarvisOrchestrator

        return JarvisOrchestrator(
            runtime=self.hermes_adapter,
            security_controller=self.security_controller,
            audit_recorder=self.audit_recorder,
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
