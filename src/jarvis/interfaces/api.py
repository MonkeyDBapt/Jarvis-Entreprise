"""HTTP API interface adapter for JARVIS Enterprise."""

from __future__ import annotations

import asyncio
import contextlib
import json
import ipaddress
import os
import re
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse
from typing import Any, Callable
from uuid import uuid4

from jarvis import __version__
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.interfaces.ui import content_bytes, legacy_content_bytes, preload, static_asset
from jarvis.interfaces.ui_preferences import load_preferences, save_preferences
from jarvis.intelligence import ModelCapability, ModelRegistry, load_model_registry, model_usage_for_selection
from jarvis.intelligence.local_models import declare_ollama_model, withdraw_model
from jarvis.capabilities import BUILTIN_CAPABILITIES
from jarvis.core import (
    Agent, AgentRegistry, CapabilityRegistry, ResourceCatalog,
    load_custom_resource_descriptors, load_custom_agent_definitions,
    load_custom_agent_manifest, save_custom_agent_manifest, load_custom_tool_definitions,
    load_custom_tool_manifest, save_custom_tool_manifest,
    synchronize_resource_catalog,
    load_organization_manifest,
    save_organization_manifest,
)
from jarvis.core.run_control import RunRegistry
from jarvis.integrations.tool_boundary import build_default_tool_registry
from jarvis.pipeline import ProcessingPipeline, register_declared_agents
from jarvis.missions import MissionStatus
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.voice import (
    LocalVoiceExecutionError,
    LocalVoiceInputError,
    LocalVoiceNotConfiguredError,
    LocalVoiceService,
)
from jarvis.voice.local_voice import MAX_AUDIO_BYTES
from jarvis.execution.scheduled_requests import MAX_SCHEDULED_REQUESTS, ScheduledRequests
from jarvis.memory import SQLiteMemoryRetriever, SQLiteMemoryStore, UserContextCategory, UserContextItem, UserContextMemory
from jarvis.personality import profile_from_preferences
from jarvis.runtime import (
    HermesAdapter, RuntimeServiceContainer, bind_host, bind_port, data_dir, trusted_origins,
)
from jarvis.skills import SkillError, SkillService
from jarvis.skills.mail import MailUnavailable
from jarvis.runtime.system_status import find_ollama_model, hermes_version, memory_usage, ollama_status
from jarvis.runtime.updates import UpdateCheckError, UpdateInstallError, check_for_updates, start_update, update_status

INTERFACE_ID = "api"
MAX_CUSTOM_AGENT_MANIFEST_BYTES = 1_048_576
MAX_ORGANIZATION_MANIFEST_BYTES = 1_048_576
MISSION_STOP_WAIT_SECONDS = 10.0


class ApiValidationError(ValueError):
    """Raised when an API request does not satisfy the interface contract."""


_SCOPE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_AGENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")

_SECURITY_SECRET_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|password|authorization|credential)\b\s*[:=]\s*(?:Bearer\s+)?[^\s,;&]+"
)


def _safe_security_text(value: object) -> object:
    if not isinstance(value, str):
        return value
    return _SECURITY_SECRET_PATTERN.sub(r"\1=[REDACTED]", value)


def _safe_security_record(record: dict[str, Any], fields: tuple[str, ...]) -> dict[str, object]:
    return {
        field: _safe_security_text(record[field])
        for field in fields
        if field in record
    }



def _optional_agent_id(payload: dict[str, Any]) -> str | None:
    value = payload.get("agent_id")
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiValidationError("agent_id must be a string or null")
    value = value.strip()
    if not value:
        raise ApiValidationError("agent_id must not be empty")
    if not _AGENT_ID_PATTERN.fullmatch(value) or any(
        part in {"", ".", ".."} for part in value.split("/")
    ):
        raise ApiValidationError("agent_id contains invalid characters or path segments")
    return value


def _optional_scope_id(payload: dict[str, Any], field_name: str) -> str | None:
    value = payload.get(field_name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ApiValidationError(f"{field_name} must be a string or null")
    value = value.strip()
    if not value:
        return None
    if not _SCOPE_ID_PATTERN.fullmatch(value):
        raise ApiValidationError(
            f"{field_name} must be 1-128 characters using letters, digits, dots, underscores or hyphens"
        )
    return value


def build_input(payload: dict[str, Any]) -> InterfaceInput:
    if not isinstance(payload, dict):
        raise ApiValidationError("request body must be a JSON object")

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ApiValidationError("message must be a non-empty string")

    metadata = payload.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ApiValidationError("metadata must be a JSON object")

    model = payload.get("model", "")
    if not isinstance(model, str):
        raise ApiValidationError("model must be a string")
    model_selection_id = payload.get("model_selection_id")
    if model_selection_id is not None:
        if not isinstance(model_selection_id, str):
            raise ApiValidationError("model_selection_id must be a string or null")
        model_selection_id = model_selection_id.strip() or None
    if model_selection_id and model.strip():
        raise ApiValidationError("model and model_selection_id are mutually exclusive")
    if model_selection_id:
        try:
            model_usage_for_selection(model_selection_id)
        except ValueError as exc:
            raise ApiValidationError(str(exc)) from exc

    task_id = payload.get("task_id")
    if task_id is not None and not isinstance(task_id, str):
        raise ApiValidationError("task_id must be a string or null")

    user_id = _optional_scope_id(payload, "user_id")
    project_id = _optional_scope_id(payload, "project_id")
    agent_id = _optional_agent_id(payload)
    request_payload: dict[str, Any] = {
        "message": message,
        "model": model,
        "task_id": task_id,
    }
    if agent_id:
        request_payload["agent_id"] = agent_id
    if user_id:
        request_payload["user_id"] = user_id
    if project_id:
        request_payload["project_id"] = project_id
    if model_selection_id:
        request_payload["model_selection_id"] = model_selection_id
    preferences = payload.get("preferences", {})
    if not isinstance(preferences, dict):
        raise ApiValidationError("preferences must be a JSON object")
    try:
        profile_from_preferences(preferences)
    except ValueError as exc:
        raise ApiValidationError(str(exc)) from exc
    if preferences:
        request_payload["preferences"] = dict(preferences)
    # Omission leaves planning under the decision core's control. A caller may
    # explicitly opt in or out, but the browser must not force planning on every turn.
    if "planning" in payload:
        if not isinstance(payload["planning"], bool):
            raise ApiValidationError("planning must be a boolean when provided")
        request_payload["planning"] = payload["planning"]

    return InterfaceInput(
        interface_id=INTERFACE_ID,
        payload=request_payload,
        request_id=str(payload.get("request_id")) if payload.get("request_id") else str(uuid4()),
        correlation_id=payload.get("correlation_id"),
        session_id=payload.get("session_id"),
        user_id=user_id,
        project_id=project_id,
        metadata=metadata,
    )


def build_request(value: InterfaceInput):
    """Compatibility helper retained for the historical API contract."""
    from jarvis.orchestrator import OrchestrationRequest

    return OrchestrationRequest(
        message=str(value.payload["message"]),
        model=str(value.payload.get("model", "")),
        session_id=value.session_id,
        task_id=value.payload.get("task_id"),
        agent_id=value.payload.get("agent_id"),
        correlation_id=value.correlation_id,
        personality_profile=profile_from_preferences(value.payload.get("preferences")),
        user_id=value.payload.get("user_id"),
        project_id=value.payload.get("project_id"),
        model_usage=(
            model_usage_for_selection(value.payload["model_selection_id"])
            if value.payload.get("model_selection_id")
            else None
        ),
    )


class ApiApplication:
    """HTTP application boundary converging on the operational pipeline."""

    def __init__(
        self,
        orchestrator_factory: Callable[[], Any] | None = None,
        *,
        pipeline_factory: Callable[[], ProcessingPipeline] | None = None,
        memory_api_host: str | None = None,
    ) -> None:
        self._memory_api_host = memory_api_host or bind_host()
        self._runs = RunRegistry()
        self._runtime_services: RuntimeServiceContainer | None = None
        self._scheduled: ScheduledRequests | None = None
        if pipeline_factory is not None and orchestrator_factory is not None:
            raise ValueError("provide pipeline_factory or orchestrator_factory, not both")

        if pipeline_factory is not None:
            self._pipeline_factory = pipeline_factory
        elif orchestrator_factory is not None:
            self._pipeline_factory = lambda: ProcessingPipeline(
                INTERFACE_ID,
                orchestrator_factory=orchestrator_factory,
            )
        else:
            self._runtime_services = RuntimeServiceContainer()
            self._pipeline_factory = lambda: ProcessingPipeline(
                INTERFACE_ID,
                orchestrator_factory=self._runtime_services.create_orchestrator,
                tool_environment=self._runtime_services.tool_environment,
                skills=self._runtime_services.skills,
            )

    def start(self) -> None:
        """Initialize durable mission recovery before the HTTP server accepts requests."""
        if self._runtime_services is not None:
            self._runtime_services.mission_manager
        if self.mission_management_allowed() and self._scheduled is None:
            self._scheduled = ScheduledRequests(
                data_dir() / "scheduled-requests.sqlite3", self._send_scheduled, self._runs.cancel,
                self._runtime_services.audit_recorder,
            )
            self._scheduled.start()

    def _send_scheduled(self, task_id: str, message: str, agent_id: str | None) -> str | None:
        payload = {"request_id": task_id, "session_id": task_id, "message": message, "agent_id": agent_id}
        output = asyncio.run(self.handle_request(payload, unattended=True))
        return None if output.success else output.error or "La tâche a échoué."

    @property
    def scheduled(self) -> ScheduledRequests:
        """Scheduled requests, available only on the local runtime API."""
        if self._scheduled is None:
            raise PermissionError("Scheduled tasks are available only on a local runtime API.")
        return self._scheduled

    @property
    def skills(self) -> SkillService:
        """Web, mail and files, available only on the local runtime API."""
        if not self.mission_management_allowed():
            raise PermissionError("These settings are available only on a local runtime API.")
        return self._runtime_services.skills

    def close(self) -> None:
        """Release process-scoped runtime services during application shutdown."""
        if self._scheduled is not None:
            self._scheduled.close()
            self._scheduled = None
        if self._runtime_services is not None:
            self._runtime_services.close()
            self._runtime_services = None

    def session_management_allowed(self) -> bool:
        """Session history is exposed only through a loopback-bound local API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    async def get_session_history(self, session_id: str, *, limit: int = 50) -> list[dict[str, str]]:
        if not self.session_management_allowed():
            raise PermissionError("La consultation des sessions est réservée à une API liée à la boucle locale.")
        if not session_id.strip():
            raise ApiValidationError("session_id must be a non-empty identifier")
        pipeline = self._pipeline_factory()
        try:
            return pipeline.session_history(session_id, limit=limit)
        finally:
            pipeline.close()

    async def get_sessions(self, *, limit: int = 100) -> list[dict[str, object]]:
        if not self.session_management_allowed():
            raise PermissionError("La consultation des sessions est réservée à une API liée à la boucle locale.")
        pipeline = self._pipeline_factory()
        try:
            return pipeline.list_sessions(limit=limit)
        finally:
            pipeline.close()

    async def delete_session(self, session_id: str) -> int:
        if not self.session_management_allowed():
            raise PermissionError("La suppression des sessions est réservée à une API liée à la boucle locale.")
        if not session_id or not session_id.strip():
            raise ApiValidationError("session_id must be a non-empty identifier")
        pipeline = self._pipeline_factory()
        try:
            return pipeline.delete_session(session_id)
        finally:
            pipeline.close()

    def mission_management_allowed(self) -> bool:
        """Mission data is available only through the local runtime API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"} and self._runtime_services is not None

    @staticmethod
    def _mission_payload(mission: Any) -> dict[str, object]:
        return {
            "id": mission.id,
            "goal": mission.goal,
            "owner_id": mission.owner_id,
            "project_id": mission.project_id,
            "status": mission.status.value,
            "created_at": mission.created_at,
            "updated_at": mission.updated_at,
            "revision": mission.revision,
            "can_resume": (
                mission.status is MissionStatus.PENDING
                and any(step.status.value != "completed" for step in mission.steps)
                and all(
                    step.status.value == "completed"
                    or (
                        step.status.value == "pending"
                        and step.replay_safe
                        and step.metadata.get("capability_id") is None
                        and isinstance(step.metadata.get("agent_id"), str)
                    )
                    for step in mission.steps
                )
            ),
            "steps": [
                {
                    "id": step.id,
                    "objective": step.objective,
                    "status": step.status.value,
                    "attempts": step.attempts,
                    "depends_on": list(step.depends_on),
                    "agent_id": step.metadata.get("agent_id"),
                    "replay_safe": step.replay_safe,
                    "error": step.error,
                }
                for step in mission.steps
            ],
        }

    def list_missions(self, *, limit: int = 50, status: str | None = None) -> list[dict[str, object]]:
        if not self.mission_management_allowed():
            raise PermissionError("Mission management is available only on a local runtime API.")
        parsed_status = MissionStatus(status) if status else None
        missions = self._runtime_services.mission_manager.list_missions(
            status=parsed_status,
            limit=limit,
        )
        return [self._mission_payload(mission) for mission in missions]

    def get_mission(self, mission_id: str) -> dict[str, object]:
        if not self.mission_management_allowed():
            raise PermissionError("Mission management is available only on a local runtime API.")
        mission = self._runtime_services.mission_manager.get_mission(mission_id)
        payload = self._mission_payload(mission)
        # Only here: the text of every step would make the list of missions heavy.
        for step, described in zip(mission.steps, payload["steps"]):
            result = step.result if isinstance(step.result, dict) else {}
            excerpt = result.get("result_excerpt")
            described["result"] = excerpt if isinstance(excerpt, str) else None
            described["result_truncated"] = result.get("truncated") is True
        return payload

    def get_mission_events(self, mission_id: str, *, after_sequence: int = 0) -> list[dict[str, object]]:
        if not self.mission_management_allowed():
            raise PermissionError("Mission management is available only on a local runtime API.")
        return [
            {
                "sequence": event.sequence,
                "event_type": event.event_type,
                "step_id": event.step_id,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "actor_id": event.actor_id,
                "created_at": event.created_at,
            }
            for event in self._runtime_services.mission_manager.list_events(
                mission_id, after_sequence=after_sequence
            )
        ]

    def cancel_mission(self, mission_id: str) -> dict[str, object]:
        if not self.mission_management_allowed():
            raise PermissionError("Mission management is available only on a local runtime API.")
        manager = self._runtime_services.mission_manager
        run = self._runs.cancel_mission(mission_id)
        if run is None:
            mission = manager.cancel_mission(mission_id, actor_id="local-user")
        else:
            # The request executing the mission records the stop once its work has ended.
            run.finished.wait(MISSION_STOP_WAIT_SECONDS)
            mission = manager.get_mission(mission_id)
        return self._mission_payload(mission)

    def cancel_request(self, request_id: str) -> bool:
        """Ask a request to stop. Return False when it is no longer running."""
        return self._runs.cancel(request_id)

    async def resume_mission(self, mission_id: str) -> dict[str, object]:
        """Resume only explicitly replay-safe work after a local operator request."""
        if not self.mission_management_allowed():
            raise PermissionError("Mission management is available only on a local runtime API.")
        orchestrator = self._runtime_services.create_orchestrator()
        # Agents live in request-scoped registries: without this step every
        # persisted agent looks missing and no mission can ever be resumed.
        if isinstance(orchestrator, JarvisOrchestrator):
            register_declared_agents(orchestrator, activate_custom=True)
        with self._runs.track(f"resume:{mission_id}", mission_id=mission_id):
            result = await orchestrator.resume_mission(mission_id)
        mission = self._runtime_services.mission_manager.get_mission(mission_id)
        return {"mission": self._mission_payload(mission), "result": result}

    def security_management_allowed(self) -> bool:
        """Permission administration is restricted to the local runtime API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"} and self._runtime_services is not None

    def get_security_approvals(self, *, status: str = "pending") -> list[dict[str, object]]:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        if status not in {"pending", "approved", "denied", "expired"}:
            raise ValueError("status must be pending, approved, denied or expired")
        fields = (
            "request_id", "subject_type", "subject_id", "action", "resource",
            "scope", "requested_by", "kind", "reason", "status", "created_at", "expires_at",
        )
        return [
            _safe_security_record(dict(item), fields)
            for item in self._runtime_services.security_controller.list_approval_requests(status=status)
        ]

    def get_security_grants(self) -> list[dict[str, object]]:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        fields = (
            "grant_id", "subject_type", "subject_id", "action", "resource",
            "scope", "created_at", "created_by", "expires_at", "remaining_uses",
            "approval_request_id",
        )
        return [
            _safe_security_record(dict(item), fields)
            for item in self._runtime_services.security_controller.list_grants()
        ]

    def get_security_audit(self, *, limit: int = 50) -> list[dict[str, object]]:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        events = self._runtime_services.audit_recorder.events()
        return [event.as_dict() for event in events[-limit:]]

    def decide_security_approval(
        self, request_id: str, *, approve: bool, grant_mode: str = "once",
        duration_seconds: int = 3600, reason: str | None = None,
    ) -> dict[str, object]:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        return self._runtime_services.decide_approval(
            request_id, approve=approve, grant_mode=grant_mode,
            duration_seconds=duration_seconds, decision_reason=reason,
        )

    def create_security_grant(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
        expires_in_seconds: int | None = None,
    ) -> None:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        self._runtime_services.grant_permission(
            subject_id, action, resource, subject_type=subject_type,
            scope=scope, expires_in_seconds=expires_in_seconds,
        )

    def revoke_security_grant(
        self, subject_id: str, action: str, resource: str, *,
        subject_type: str = "principal", scope: str = "global",
    ) -> None:
        if not self.security_management_allowed():
            raise PermissionError("Security management is available only on a local runtime API.")
        self._runtime_services.revoke_permission(
            subject_id, action, resource, subject_type=subject_type, scope=scope,
        )

    def get_services(self) -> list[dict[str, object]]:
        """Return health snapshots without initializing or starting any service."""
        if not self.security_management_allowed():
            raise PermissionError("Service discovery is available only on a local runtime API.")
        return [
            item.as_dict()
            for item in self._runtime_services.service_registry.check_all_health()
        ]

    def is_busy(self) -> bool:
        """Return True while a request is being answered."""
        return self._runs.active()

    def get_system_status(self) -> dict[str, object]:
        """Return the state of this computer, without starting or loading anything."""
        if not self.security_management_allowed():
            raise PermissionError("System status is available only on a local runtime API.")
        adapter = self._runtime_services.hermes_adapter
        return {
            "version": __version__,
            "engine": {"ready": bool(adapter.readiness()["ready"]), "version": hermes_version(adapter.hermes_dir)},
            "memory": memory_usage(),
            "ollama": ollama_status(self._local_model_urls()),
        }

    @staticmethod
    def _local_model_urls() -> list[str]:
        try:
            models = [model for model in load_model_registry().list() if not model.online]
        except ValueError:
            return []
        urls = [model.configuration.provider_configuration.get("base_url") for model in models]
        return [url.strip() for url in urls if isinstance(url, str) and url.strip()]

    def add_local_model(self, name: object) -> list[dict[str, object]]:
        """Declare a model already installed in Ollama, so that it can be chosen."""
        if not self.security_management_allowed():
            raise PermissionError("Model management is available only on a local runtime API.")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Le nom du modèle est obligatoire.")
        root = find_ollama_model(name.strip(), self._local_model_urls())
        if root is None:
            raise ValueError("Ce modèle n'est pas installé dans Ollama, ou Ollama ne répond pas.")
        declare_ollama_model(name.strip(), root)
        return self.get_models()

    def remove_model(self, model_id: str) -> list[dict[str, object]]:
        """Take a model out of the list. It stays installed."""
        if not self.security_management_allowed():
            raise PermissionError("Model management is available only on a local runtime API.")
        withdraw_model(model_id)
        return self.get_models()

    def organization_management_allowed(self) -> bool:
        """Only expose organizational configuration over a loopback-bound API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def get_organization_manifest(self) -> dict[str, object]:
        if not self.organization_management_allowed():
            raise PermissionError("Organization management is available only on loopback.")
        return load_organization_manifest()

    def save_organization(self, poles: object) -> dict[str, object]:
        if not self.organization_management_allowed():
            raise PermissionError("Organization management is available only on loopback.")
        return save_organization_manifest({"version": 1, "poles": poles})

    def get_custom_agent_profiles(self) -> list[dict[str, object]]:
        """Expose the validated editable custom-agent manifest for loopback management."""
        document = load_custom_agent_manifest()
        entries = document.get("agents")
        if not isinstance(entries, list):
            raise ValueError("Le registre d'agents doit contenir une liste.")
        return [dict(entry) for entry in entries if isinstance(entry, dict)]

    def save_custom_agent_profiles(self, entries: object) -> list[dict[str, object]]:
        """Validate and atomically persist custom-agent profiles."""
        if not isinstance(entries, list):
            raise ValueError("Le champ 'agents' doit être une liste.")
        document = save_custom_agent_manifest({"version": 1, "agents": entries})
        saved = document.get("agents")
        if not isinstance(saved, list):
            raise ValueError("Le registre enregistré est invalide.")
        return [dict(entry) for entry in saved if isinstance(entry, dict)]

    def custom_tools_allowed(self) -> bool:
        """Only expose custom-tool declarations over a loopback-bound API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def get_custom_tool_profiles(self) -> list[dict[str, object]]:
        document = load_custom_tool_manifest()
        entries = document.get("tools")
        if not isinstance(entries, list):
            raise ValueError("Le registre d'outils doit contenir une liste.")
        return [dict(entry) for entry in entries if isinstance(entry, dict)]

    def save_custom_tool_profiles(self, entries: object) -> list[dict[str, object]]:
        if not isinstance(entries, list):
            raise ValueError("Le champ 'tools' doit être une liste.")
        document = save_custom_tool_manifest({"version": 1, "tools": entries})
        saved = document.get("tools")
        if not isinstance(saved, list):
            raise ValueError("Le registre d'outils enregistré est invalide.")
        return [dict(entry) for entry in saved if isinstance(entry, dict)]

    def get_custom_agents(self) -> list[dict[str, object]]:
        """Expose enabled custom-agent profiles without runtime configuration or secrets."""
        return [
            {
                "id": agent.id,
                "name": agent.name,
                "role": agent.role,
                "description": agent.description,
                "capabilities": list(agent.capabilities),
                "enabled": True,
            }
            for agent in load_custom_agent_definitions()
        ]

    def get_models(self) -> list[dict[str, object]]:
        """Expose configured text-generation models without provider secrets."""
        registry = load_model_registry()
        return [
            {
                "id": model.id,
                "name": model.name,
                "provider": model.provider,
                "model_id": model.model_id,
                "model_type": model.model_type.value,
                "capabilities": [capability.value for capability in model.capabilities],
                "description": model.description,
                "online": model.online,
            }
            for model in registry.list()
            if model.supports(ModelCapability.TEXT_GENERATION)
        ]

    def get_resources(self, warnings: list[str] | None = None) -> list[dict[str, object]]:
        """Build a fresh, secret-free resource snapshot from current local registries.

        An invalid model registry only hides the models when ``warnings`` is given.
        """
        try:
            models = load_model_registry()
        except ValueError:
            if warnings is None:
                raise
            models = ModelRegistry()
            warnings.append("Modèles masqués : le registre local (models.json) est invalide ou incomplet.")
        agents = AgentRegistry()
        agents.register(
            Agent(
                id="jarvis-assistant",
                name="Valko Assistant",
                role="general assistant",
                description="First operational Valko agent connected to the orchestration runtime.",
                capabilities=[capability.id for capability in BUILTIN_CAPABILITIES],
            )
        )
        for agent in load_custom_agent_definitions():
            if not agents.contains(agent.id):
                agents.register(agent)
        capabilities = CapabilityRegistry()
        for capability in BUILTIN_CAPABILITIES:
            capabilities.register(capability)
        tools = build_default_tool_registry()
        for tool in load_custom_tool_definitions():
            if not tools.contains(tool.id):
                tools.register(tool)
        catalog = ResourceCatalog()
        synchronize_resource_catalog(
            catalog,
            models=models,
            agents=agents,
            capabilities=capabilities,
            tools=tools,
        )
        # Custom entries are descriptive metadata only and live in a separate
        # namespace; they cannot replace built-in models, agents, tools or capabilities.
        for descriptor in load_custom_resource_descriptors():
            catalog.register(descriptor)
        return [
            {
                "id": resource.id,
                "kind": resource.kind.value,
                "name": resource.name,
                "description": resource.description,
                "capabilities": list(resource.capabilities),
                "constraints": dict(resource.constraints),
                "metadata": dict(resource.metadata),
                "enabled": resource.enabled,
            }
            for resource in sorted(catalog.list(), key=lambda item: item.id)
        ]

    def local_voice_status(self) -> dict[str, object]:
        """Report local speech engine availability without exposing configured paths."""
        try:
            status = LocalVoiceService().status()
            status["configuration_valid"] = True
            return status
        except LocalVoiceNotConfiguredError:
            return {
                "transcription_available": False,
                "synthesis_available": False,
                "local_only": True,
                "automatic_downloads": False,
                "configuration_valid": False,
            }

    def transcribe_local_audio(self, audio: bytes) -> str:
        return LocalVoiceService().transcribe(audio)

    def synthesize_local_speech(self, text: str, **options: str) -> bytes:
        return LocalVoiceService().synthesize(text, **options)

    def local_voice_allowed(self) -> bool:
        """Keep microphone audio and generated speech endpoints on loopback only."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def memory_management_allowed(self) -> bool:
        """Only expose user-memory management over a loopback-bound API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def custom_agents_allowed(self) -> bool:
        """Only expose personalized agent profiles over a loopback-bound API."""
        host = self._memory_api_host.strip().lower()
        return host in {"127.0.0.1", "localhost", "::1"}

    def configure_memory_api_host(self, host: str) -> None:
        """Bind memory endpoint policy to the actual HTTP server host."""
        self._memory_api_host = host

    def _open_user_context_memory(self) -> UserContextMemory:
        path = data_dir() / "memory.sqlite3"
        store = SQLiteMemoryStore(path)
        retriever = SQLiteMemoryRetriever(path)
        return UserContextMemory(store, retriever)

    @staticmethod
    def _user_memory_record(memory: Any) -> dict[str, object]:
        metadata = memory.metadata
        return {
            "id": memory.id,
            "content": memory.content,
            "category": metadata.get("category", "preference"),
            "project_id": metadata.get("project_id"),
            "source": metadata.get("source", "explicit"),
            "created_at": metadata.get("created_at"),
            "updated_at": metadata.get("updated_at"),
        }

    def list_user_memories(
        self,
        user_id: str,
        project_id: str | None = None,
        *,
        limit: int = 100,
    ) -> list[dict[str, object]]:
        if not self.memory_management_allowed():
            raise PermissionError("La gestion de mémoire utilisateur est réservée à une API liée à la boucle locale.")
        user_id = _optional_scope_id({"user_id": user_id}, "user_id") or ""
        if not user_id:
            raise ApiValidationError("user_id is required to list memories")
        project_id = _optional_scope_id({"project_id": project_id}, "project_id")
        if limit < 1 or limit > 200:
            raise ApiValidationError("limit must be between 1 and 200")
        memory = self._open_user_context_memory()
        try:
            items = memory.list_items(user_id=user_id, project_id=project_id, limit=limit)
            records = []
            for item in items:
                stored = memory.store.get(item.memory_id) if item.memory_id else None
                if stored is not None:
                    records.append(self._user_memory_record(stored))
            return records
        finally:
            memory.close()

    def export_user_memories(self, user_id: str) -> list[dict[str, object]]:
        """Export all non-sensitive user-context memories without a UI listing limit."""
        if not self.memory_management_allowed():
            raise PermissionError("La gestion de mémoire utilisateur est réservée à une API liée à la boucle locale.")
        user_id = _optional_scope_id({"user_id": user_id}, "user_id") or ""
        if not user_id:
            raise ApiValidationError("user_id is required to export memories")
        memory = self._open_user_context_memory()
        try:
            items = memory.export_items(user_id=user_id, allow_sensitive=False)
            return [
                {
                    "id": item.id,
                    "content": item.content,
                    "category": item.metadata.get("category", "unknown"),
                    "user_id": user_id,
                    "project_id": item.metadata.get("project_id"),
                    "source": item.metadata.get("source", "explicit"),
                    "created_at": item.metadata.get("created_at"),
                    "updated_at": item.metadata.get("updated_at"),
                    "lifecycle_state": item.metadata.get("lifecycle_state", "active"),
                }
                for item in items
            ]
        finally:
            memory.close()

    def forget_all_user_memories(self, user_id: str, project_id: str | None = None) -> int:
        """Delete a project's memories or every memory belonging to one profile."""
        if not self.memory_management_allowed():
            raise PermissionError("La gestion de mémoire utilisateur est réservée à une API liée à la boucle locale.")
        user_id = _optional_scope_id({"user_id": user_id}, "user_id") or ""
        if not user_id:
            raise ApiValidationError("user_id is required to delete memories")
        project_id = _optional_scope_id({"project_id": project_id}, "project_id")
        memory = self._open_user_context_memory()
        try:
            return memory.forget_all(user_id=user_id, project_id=project_id)
        finally:
            memory.close()

    def remember_user_memory(self, payload: dict[str, Any]) -> dict[str, object]:
        if not self.memory_management_allowed():
            raise PermissionError("La gestion de mémoire utilisateur est réservée à une API liée à la boucle locale.")
        allowed_fields = {"user_id", "project_id", "content", "category", "sensitive"}
        unknown_fields = set(payload) - allowed_fields
        if unknown_fields:
            raise ApiValidationError("Unknown memory fields: " + ", ".join(sorted(unknown_fields)))
        user_id = _optional_scope_id(payload, "user_id")
        if not user_id:
            raise ApiValidationError("user_id is required to remember a memory")
        project_id = _optional_scope_id(payload, "project_id")
        content = payload.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ApiValidationError("content must be a non-empty string")
        if len(content.strip()) > 2000:
            raise ApiValidationError("content must not exceed 2000 characters")
        if payload.get("sensitive", False):
            raise PermissionError("L'interface Web ne peut pas enregistrer de mémoire sensible.")
        try:
            category = UserContextCategory(payload.get("category", UserContextCategory.PREFERENCE.value))
        except ValueError as exc:
            raise ApiValidationError("category must be profile, preference, project or conversation") from exc

        memory = self._open_user_context_memory()
        try:
            stored = memory.remember(
                UserContextItem(
                    content=content.strip(),
                    category=category,
                    user_id=user_id,
                    project_id=project_id,
                    source="explicit-web",
                    sensitive=False,
                ),
                allow_sensitive=False,
            )
            return self._user_memory_record(stored)
        finally:
            memory.close()

    def forget_user_memory(
        self,
        memory_id: str,
        user_id: str,
        project_id: str | None = None,
    ) -> bool:
        if not self.memory_management_allowed():
            raise PermissionError("La gestion de mémoire utilisateur est réservée à une API liée à la boucle locale.")
        if not memory_id or not _SCOPE_ID_PATTERN.fullmatch(memory_id):
            raise ApiValidationError("memory_id must be a valid identifier")
        user_id = _optional_scope_id({"user_id": user_id}, "user_id") or ""
        if not user_id:
            raise ApiValidationError("user_id is required to forget a memory")
        project_id = _optional_scope_id({"project_id": project_id}, "project_id")
        memory = self._open_user_context_memory()
        try:
            existing = memory.store.get(memory_id)
            if existing is None:
                return False
            metadata = existing.metadata
            if metadata.get("context_domain") != "user" or metadata.get("user_id") != user_id:
                raise PermissionError("Cette mémoire n'appartient pas à l'identifiant utilisateur indiqué.")
            allowed_projects = {project_id, None} if project_id is not None else {None}
            if metadata.get("project_id") not in allowed_projects:
                raise PermissionError("Cette mémoire appartient à un autre espace projet.")
            return memory.forget(memory_id, user_id=user_id)
        finally:
            memory.close()

    async def handle_request(
        self, payload: dict[str, Any], *, on_delta: Callable[[str | None], None] | None = None,
        unattended: bool = False,
    ) -> InterfaceOutput:
        """Process one request. ``on_delta`` receives the answer while it is written."""
        try:
            value = build_input(payload)
        except (ApiValidationError, TypeError, ValueError) as exc:
            request_id = payload.get("request_id") if isinstance(payload, dict) else None
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=request_id,
                payload={},
                success=False,
                error=str(exc),
                metadata={"error_type": "validation"},
            )

        if not self.memory_management_allowed() and any(
            (value.session_id, value.user_id, value.project_id)
        ):
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=value.request_id,
                payload={},
                success=False,
                error="Les sessions et le contexte utilisateur/projet nécessitent une API liée à la boucle locale.",
                metadata={"error_type": "authorization"},
            )

        pipeline = None
        try:
            pipeline = self._pipeline_factory()
            with self._runs.track(value.request_id, on_delta=on_delta) as run:
                run.unattended = unattended
                output = await pipeline.process(value)
            metadata = dict(output.metadata)
            if not output.success:
                metadata.setdefault("error_type", "execution")
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=output.request_id or value.request_id,
                correlation_id=output.correlation_id,
                session_id=output.session_id,
                user_id=output.user_id,
                project_id=output.project_id,
                payload=dict(output.payload),
                success=output.success,
                error=output.error,
                metadata=metadata,
            )
        except Exception as exc:
            request_id = payload.get("request_id") if isinstance(payload, dict) else None
            return InterfaceOutput(
                interface_id=INTERFACE_ID,
                request_id=request_id,
                payload={},
                success=False,
                error=f"Valko execution error: {exc}",
                metadata={"error_type": "execution"},
            )
        finally:
            if pipeline is not None:
                pipeline.close()


def _json_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _output_dict(output: InterfaceOutput) -> dict[str, Any]:
    return {
        "interface_id": output.interface_id,
        "request_id": output.request_id,
        "correlation_id": output.correlation_id,
        "session_id": output.session_id,
        "user_id": output.user_id,
        "project_id": output.project_id,
        "success": output.success,
        "payload": dict(output.payload),
        "error": output.error,
        "cancelled": output.metadata.get("error_type") == "cancelled",
    }


def make_handler(application: ApiApplication):
    """Create an HTTP handler bound to one API application instance."""

    class ApiHandler(BaseHTTPRequestHandler):
        server_version = "JARVIS-Enterprise-API/1.0"

        def _trusted_loopback_request(self) -> bool:
            """Reject DNS-rebinding and cross-origin access to local mission controls."""
            host_header = self.headers.get("Host", "").strip()
            origin = self.headers.get("Origin")
            if origin and origin.rstrip("/").lower() in trusted_origins():
                return True
            try:
                parsed_host = urlparse("//" + host_header)
                hostname = parsed_host.hostname
                if hostname is None:
                    return False
                is_loopback = hostname.lower() == "localhost" or ipaddress.ip_address(hostname).is_loopback
            except ValueError:
                return False
            if not is_loopback:
                return False

            if origin:
                parsed_origin = urlparse(origin)
                if (
                    parsed_origin.scheme not in {"http", "https"}
                    or not parsed_origin.netloc
                    or parsed_origin.path
                    or parsed_origin.netloc.lower() != host_header.lower()
                ):
                    return False
            if self.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
                return False
            return True

        def _reject_untrusted_request(self) -> bool:
            """Refuse browser-driven access to /v1 endpoints from another website.

            A web page can submit a ``text/plain`` POST to 127.0.0.1 without any
            CORS preflight, or reach it through DNS rebinding. On a loopback bind
            the whole versioned API therefore requires a loopback Host and a
            same-origin caller. On other binds only cross-site writes are refused.
            """
            if not urlparse(self.path).path.startswith("/v1/"):
                return False
            if application.memory_management_allowed():
                trusted = self._trusted_loopback_request()
            elif self.command in {"POST", "PUT", "DELETE"}:
                trusted = self._same_origin_request()
            else:
                trusted = True
            if not trusted:
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "The Valko API accepts only same-origin requests."},
                )
            return not trusted

        def _same_origin_request(self) -> bool:
            origin = self.headers.get("Origin")
            if origin and origin.rstrip("/").lower() in trusted_origins():
                return True
            if self.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
                return False
            return not origin or (
                urlparse(origin).netloc.lower() == self.headers.get("Host", "").strip().lower()
            )

        def _send_json(self, status: HTTPStatus, body: dict[str, Any]) -> None:
            data = _json_bytes(body)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _stream_answer(self, payload: dict[str, Any]) -> None:
            """Send one JSON object per line: pieces of the answer, then the full result."""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            lock = threading.Lock()

            def send(body: dict[str, Any]) -> None:
                # A closed page does not stop the request: its answer joins the history.
                with lock, contextlib.suppress(OSError):
                    self.wfile.write(_json_bytes(body) + b"\n")
                    self.wfile.flush()

            output = asyncio.run(
                application.handle_request(payload, on_delta=lambda text: send({"delta": text}))
            )
            send(_output_dict(output))

        def _send_audio(self, audio: bytes) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(audio)))
            self.end_headers()
            try:
                self.wfile.write(audio)
            except ConnectionError:
                # The user stopped the voice before this part was sent.
                self.close_connection = True

        def do_GET(self) -> None:  # noqa: N802
            if self._reject_untrusted_request():
                return
            request_path = urlparse(self.path).path
            if request_path == "/legacy":
                data = legacy_content_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if request_path.startswith("/static/"):
                asset_path = request_path[len("/static/"):]
                try:
                    content_type, data = static_asset(asset_path)
                except (FileNotFoundError, OSError):
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "static asset not found"})
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if request_path == "/":
                data = content_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if request_path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok", "interface": INTERFACE_ID, "version": __version__})
                return
            if request_path == "/ready":
                readiness = HermesAdapter().readiness()
                status = HTTPStatus.OK if readiness["ready"] else HTTPStatus.SERVICE_UNAVAILABLE
                self._send_json(status, {
                    "status": "ready" if readiness["ready"] else "not_ready",
                    "interface": INTERFACE_ID,
                    "runtime": readiness,
                })
                return
            local_path = urlparse(self.path).path
            if local_path == "/v1/ui-preferences":
                self._handle_ui_preferences()
                return
            if local_path in {"/v1/updates", "/v1/updates/status"}:
                if not self._trusted_loopback_request() or not application.security_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local management endpoints require a same-origin loopback request."})
                    return
                try:
                    if local_path == "/v1/updates/status":
                        self._send_json(HTTPStatus.OK, update_status())
                    else:
                        self._send_json(HTTPStatus.OK, check_for_updates(self.server.server_address[1]))
                except UpdateCheckError as exc:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                return
            if local_path in {"/v1/services", "/v1/system", "/v1/security/approvals", "/v1/security/grants", "/v1/security/audit"}:
                if not self._trusted_loopback_request() or not application.security_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local management endpoints require a same-origin loopback request."})
                    return
                query = parse_qs(urlparse(self.path).query)
                try:
                    if local_path == "/v1/services":
                        payload = {"services": application.get_services()}
                    elif local_path == "/v1/system":
                        payload = application.get_system_status()
                    elif local_path == "/v1/security/approvals":
                        state = query.get("status", ["pending"])[0]
                        approvals = application.get_security_approvals(status=state)
                        payload = {"approvals": approvals, "count": len(approvals)}
                    elif local_path == "/v1/security/grants":
                        grants = application.get_security_grants()
                        payload = {"grants": grants, "count": len(grants)}
                    else:
                        limit = int(query.get("limit", ["50"])[0])
                        events = application.get_security_audit(limit=limit)
                        payload = {"events": events, "count": len(events)}
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Local management data is unavailable."})
                    return
                self._send_json(HTTPStatus.OK, payload)
                return
            mission_path = urlparse(self.path).path
            if mission_path == "/v1/skills":
                self._handle_skills(mission_path)
                return
            if mission_path == "/v1/tasks":
                self._handle_tasks(mission_path)
                return
            if mission_path == "/v1/missions":
                if not self._trusted_loopback_request() or not application.mission_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Mission management is available only to same-origin loopback requests."})
                    return
                query = parse_qs(urlparse(self.path).query)
                try:
                    limit = int(query.get("limit", ["50"])[0])
                    status = query.get("status", [None])[0]
                    missions = application.list_missions(limit=limit, status=status)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Mission listing failed."})
                    return
                self._send_json(HTTPStatus.OK, {"missions": missions, "count": len(missions)})
                return
            mission_events_prefix = "/v1/missions/"
            if mission_path.startswith(mission_events_prefix) and mission_path.endswith("/events"):
                if not self._trusted_loopback_request() or not application.mission_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Mission management is available only to same-origin loopback requests."})
                    return
                mission_id = unquote(mission_path[len(mission_events_prefix):-len("/events")]).strip("/")
                query = parse_qs(urlparse(self.path).query)
                try:
                    after_sequence = int(query.get("after", ["0"])[0])
                    events = application.get_mission_events(mission_id, after_sequence=after_sequence)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "mission not found"})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Mission event listing failed."})
                    return
                self._send_json(HTTPStatus.OK, {"mission_id": mission_id, "events": events})
                return
            if mission_path.startswith(mission_events_prefix):
                if not self._trusted_loopback_request() or not application.mission_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Mission management is available only to same-origin loopback requests."})
                    return
                mission_id = unquote(mission_path[len(mission_events_prefix):]).strip("/")
                try:
                    mission = application.get_mission(mission_id)
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "mission not found"})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Mission lookup failed."})
                    return
                self._send_json(HTTPStatus.OK, mission)
                return
            if request_path == "/v1/organization":
                if not application.organization_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Organization management is available only on loopback."})
                    return
                try:
                    organization = application.get_organization_manifest()
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Organization manifest unavailable; validate the local configuration."})
                    return
                self._send_json(HTTPStatus.OK, organization)
                return
            if request_path == "/v1/tools/manage":
                if not self._trusted_loopback_request() or not application.custom_tools_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Custom tool management is available only to same-origin loopback requests."})
                    return
                try:
                    tools = application.get_custom_tool_profiles()
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Custom tool registry unavailable; validate the local configuration."})
                    return
                self._send_json(HTTPStatus.OK, {"tools": tools, "restart_required": True})
                return
            if request_path == "/v1/agents/manage":
                if not application.custom_agents_allowed():
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "Custom agent management is available only on loopback."},
                    )
                    return
                try:
                    profiles = application.get_custom_agent_profiles()
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "Custom agent registry unavailable; validate the local configuration."},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"agents": profiles})
                return
            if request_path == "/v1/agents":
                if not application.custom_agents_allowed():
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "Custom agent profiles are available only on loopback."},
                    )
                    return
                try:
                    agents = application.get_custom_agents()
                except Exception:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "Custom agent registry unavailable; validate the local configuration."},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"agents": agents})
                return
            if request_path == "/v1/models":
                try:
                    models = application.get_models()
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Valko model registry error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"models": models})
                return
            if urlparse(self.path).path == "/v1/resources":
                try:
                    warnings: list[str] = []
                    resources = application.get_resources(warnings)
                except Exception:
                    # Never return raw provider configuration or internal exceptions from
                    # the resource inventory endpoint.
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "Resource catalog unavailable; validate the local configuration."},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"resources": resources, "count": len(resources), "warnings": warnings})
                return
            if urlparse(self.path).path == "/v1/voice/status":
                if not application.local_voice_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local voice endpoints are available only on loopback."})
                    return
                self._send_json(HTTPStatus.OK, application.local_voice_status())
                return
            if urlparse(self.path).path == "/v1/memories/export":
                if not application.memory_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "User memory management is available only on loopback."})
                    return
                query = parse_qs(urlparse(self.path).query)
                user_id = query.get("user_id", [""])[0]
                try:
                    memories = application.export_user_memories(user_id)
                except (ApiValidationError, TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Valko memory export error: {exc}"})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"user_id": user_id, "memories": memories, "sensitive_included": False},
                )
                return
            if urlparse(self.path).path == "/v1/memories":
                if not application.memory_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "User memory management is available only on loopback."})
                    return
                query = parse_qs(urlparse(self.path).query)
                user_id = query.get("user_id", [""])[0]
                project_id = query.get("project_id", [None])[0]
                try:
                    limit = int(query.get("limit", ["100"])[0])
                    memories = application.list_user_memories(user_id, project_id, limit=limit)
                except (ApiValidationError, TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Valko memory listing error: {exc}"})
                    return
                self._send_json(HTTPStatus.OK, {"memories": memories})
                return
            if request_path == "/v1/sessions":
                if not application.session_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Session history is available only on loopback."})
                    return
                try:
                    sessions = asyncio.run(application.get_sessions())
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Valko session listing error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"sessions": sessions})
                return

            prefix = "/v1/sessions/"
            suffix = "/messages"
            if request_path.startswith(prefix) and request_path.endswith(suffix):
                if not application.session_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Session history is available only on loopback."})
                    return
                # The browser percent-encodes identifiers containing spaces or accents.
                session_id = unquote(request_path[len(prefix):-len(suffix)].strip("/"))
                if not session_id:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "session_id must be a non-empty identifier"})
                    return
                try:
                    messages = asyncio.run(application.get_session_history(session_id))
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": f"Valko session history error: {exc}"},
                    )
                    return
                self._send_json(HTTPStatus.OK, {"session_id": session_id, "messages": messages})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def _install_update(self) -> None:
            """Start the official update script. The request carries no parameter on purpose."""
            if not self._trusted_loopback_request() or not application.security_management_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Updates require a same-origin loopback request."})
                return
            # Browsers never send this type to another site without asking it first.
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json."})
                return
            if application.is_busy():
                self._send_json(HTTPStatus.CONFLICT, {"error": "Valko traite une demande. Attendez sa réponse ou arrêtez-la, puis réessayez."})
                return
            try:
                start_update(self.server.server_address[1])
            except UpdateInstallError as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.ACCEPTED, update_status())

        def _handle_ui_preferences(self) -> None:
            """Hand the display choices of the browser over to the window of Valko.exe."""
            if not self._trusted_loopback_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Display choices require a same-origin loopback request."})
                return
            try:
                if self.command == "POST":
                    save_preferences(self._read_small_json().get("choices"))
                self._send_json(HTTPStatus.OK, {"choices": load_preferences()})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except OSError:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Les réglages d'affichage n'ont pas pu être enregistrés."})

        def _handle_models(self, route: str) -> None:
            """Add an installed Ollama model to the list, or take a model out of it."""
            if not self._trusted_loopback_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Model management requires a same-origin loopback request."})
                return
            try:
                if self.command == "DELETE":
                    models = application.remove_model(unquote(route.removeprefix("/v1/models/")))
                else:
                    models = application.add_local_model(self._read_small_json().get("name"))
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except KeyError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ce modèle n'est plus dans la liste."})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except OSError:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "La liste des modèles n'a pas pu être enregistrée."})
            else:
                self._send_json(HTTPStatus.OK, {"models": models})

        def _handle_tasks(self, route: str) -> None:
            """Serve the scheduled requests: list, create, pause, resume and delete."""
            if not self._trusted_loopback_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Scheduled tasks require a same-origin loopback request."})
                return
            task_id, _, action = unquote(route.removeprefix("/v1/tasks").strip("/")).partition("/")
            try:
                tasks = application.scheduled
                if self.command == "GET" and not task_id:
                    body: dict[str, Any] = {"tasks": tasks.describe_all(), "limit": MAX_SCHEDULED_REQUESTS}
                elif self.command == "POST" and not task_id:
                    body = {"task": tasks.create(**self._read_new_task())}
                elif self.command == "POST" and action in {"pause", "resume"}:
                    getattr(tasks, action)(task_id)
                    body = {"task": tasks.describe(task_id)}
                elif self.command == "DELETE" and task_id and not action:
                    tasks.remove(task_id)
                    body = {"deleted": True}
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except KeyError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Cette tâche n'existe plus."})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            else:
                self._send_json(HTTPStatus.OK, body)

        def _handle_skills(self, route: str) -> None:
            """Serve the mailbox, the folders and the tidy plans of the owner."""
            if not self._trusted_loopback_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "These settings require a same-origin loopback request."})
                return
            plan_match = re.fullmatch(r"/v1/skills/plans/([a-z0-9-]+)/(apply|dismiss|undo)", route)
            try:
                skills = application.skills
                body: dict[str, Any] = {}
                if self.command == "GET" and route == "/v1/skills":
                    pass
                elif self.command == "POST" and route == "/v1/skills/folders":
                    skills.set_folders(self._read_small_json().get("folders"))
                elif self.command == "POST" and route == "/v1/skills/mail":
                    payload = self._read_small_json()
                    skills.connect_mail(payload.get("address"), payload.get("password"), payload.get("host"))
                elif self.command == "DELETE" and route == "/v1/skills/mail":
                    skills.disconnect_mail()
                elif self.command == "POST" and plan_match is not None:
                    plan_id, action = plan_match.groups()
                    if action == "undo":
                        plan, restored, missing = skills.undo(plan_id)
                        body = {"plan": plan, "restored": restored, "missing": len(missing)}
                    else:
                        body = {"plan": getattr(skills, action)(plan_id)}
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return
                body |= skills.describe()
            except KeyError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ce rangement n'existe plus."})
            except (SkillError, MailUnavailable) as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except OSError:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Le réglage n'a pas pu être enregistré."})
            else:
                self._send_json(HTTPStatus.OK, body)

        def _read_small_json(self) -> dict[str, Any]:
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("Content-Type must be application/json.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65_536:
                raise ValueError("La demande est vide ou trop longue.")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def _read_new_task(self) -> dict[str, Any]:
            payload = self._read_small_json()
            message, first, repeat = (payload.get(key) for key in ("message", "first_run_at", "repeat"))
            if not isinstance(message, str) or not isinstance(first, str) or not isinstance(repeat, (str, type(None))):
                raise ValueError("message, first_run_at et repeat doivent être des textes.")
            return {
                "message": message,
                # Python 3.10 does not read the "Z" suffix sent by browsers.
                "first_run_at": datetime.fromisoformat(first.replace("Z", "+00:00")),
                "repeat": repeat or None,
                "agent_id": _optional_agent_id(payload),
            }

        def do_POST(self) -> None:  # noqa: N802
            if self._reject_untrusted_request():
                return
            route = urlparse(self.path).path
            if route == "/v1/tasks" or route.startswith("/v1/tasks/"):
                self._handle_tasks(route)
                return
            if route.startswith("/v1/skills/"):
                self._handle_skills(route)
                return
            if route == "/v1/models":
                self._handle_models(route)
                return
            if route == "/v1/ui-preferences":
                self._handle_ui_preferences()
                return
            if route == "/v1/updates/install":
                self._install_update()
                return
            mission_cancel_match = re.fullmatch(r"/v1/missions/([^/]+)/cancel", route)
            mission_resume_match = re.fullmatch(r"/v1/missions/([^/]+)/resume", route)
            request_cancel_match = re.fullmatch(r"/v1/requests/([^/]+)/cancel", route)
            if request_cancel_match is not None:
                if application.cancel_request(unquote(request_cancel_match.group(1))):
                    self._send_json(HTTPStatus.OK, {"cancelled": True})
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Cette demande n'est plus en cours."})
                return
            approval_decision_match = re.fullmatch(r"/v1/security/approvals/([^/]+)/decision", route)
            if route not in {
                "/v1/requests",
                "/v1/memories",
                "/v1/organization",
                "/v1/voice/transcribe",
                "/v1/voice/synthesize",
            } and mission_cancel_match is None and mission_resume_match is None and approval_decision_match is None and route != "/v1/security/grants":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            if approval_decision_match is not None or route == "/v1/security/grants":
                if not self._trusted_loopback_request() or not application.security_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Security decisions require a same-origin loopback request."})
                    return
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json."})
                    return
            if mission_cancel_match is not None:
                if not self._trusted_loopback_request() or not application.mission_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Mission management is available only to same-origin loopback requests."})
                    return
                try:
                    mission = application.cancel_mission(unquote(mission_cancel_match.group(1)))
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "mission not found"})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, mission)
                return
            if mission_resume_match is not None:
                if not self._trusted_loopback_request() or not application.mission_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Mission resume is available only to same-origin loopback requests."})
                    return
                try:
                    resumed = asyncio.run(
                        application.resume_mission(unquote(mission_resume_match.group(1)))
                    )
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "mission not found"})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                    return
                self._send_json(HTTPStatus.OK, resumed)
                return
            if route == "/v1/organization" and not application.organization_management_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Organization management is available only on loopback."})
                return
            if route in {"/v1/voice/transcribe", "/v1/voice/synthesize"} and not application.local_voice_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local voice endpoints are available only on loopback."})
                return
            if route == "/v1/voice/synthesize":
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json."})
                    return
            if route == "/v1/voice/transcribe":
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type not in {"audio/wav", "audio/x-wav"}:
                    self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be audio/wav."})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content-Length must be an integer."})
                    return
                if length <= 0 or length > MAX_AUDIO_BYTES:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Audio body is empty or exceeds the size limit."})
                    return
                audio = self.rfile.read(length)
                if len(audio) != length:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Audio body ended before Content-Length."})
                    return
                try:
                    text = application.transcribe_local_audio(audio)
                except LocalVoiceInputError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except LocalVoiceNotConfiguredError:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Local transcription is not configured; no engine or model was downloaded."})
                    return
                except TimeoutError:
                    self._send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": "Local transcription timed out."})
                    return
                except LocalVoiceExecutionError:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": "Local transcription failed; check the installed engine and model locally."})
                    return
                self._send_json(HTTPStatus.OK, {"text": text, "local": True})
                return

            if route == "/v1/memories" and not application.memory_management_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "User memory management is available only on loopback."})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0:
                    raise ValueError("request body is empty")
                if route == "/v1/organization" and length > MAX_ORGANIZATION_MANIFEST_BYTES:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Organization manifest exceeds the size limit."})
                    return
                if route == "/v1/voice/synthesize" and length > 8192:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Synthesis request exceeds the size limit."})
                    return
                if (approval_decision_match is not None or route == "/v1/security/grants") and length > 16384:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Security request exceeds the size limit."})
                    return
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("request body must be a JSON object")
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"invalid JSON request: {exc}"},
                )
                return

            if approval_decision_match is not None:
                try:
                    if set(payload) - {"approve", "grant_mode", "duration_seconds", "reason"}:
                        raise ValueError("Unknown approval decision fields.")
                    approve = payload.get("approve")
                    if not isinstance(approve, bool):
                        raise ValueError("approve must be a boolean.")
                    mode = payload.get("grant_mode", "once")
                    if mode not in {"once", "temporary", "permanent"}:
                        raise ValueError("grant_mode must be once, temporary or permanent.")
                    duration = payload.get("duration_seconds", 3600)
                    if isinstance(duration, bool) or not isinstance(duration, int):
                        raise ValueError("duration_seconds must be an integer.")
                    reason = payload.get("reason")
                    if reason is not None and (not isinstance(reason, str) or len(reason) > 1000):
                        raise ValueError("reason must be a string of at most 1000 characters.")
                    result = application.decide_security_approval(
                        unquote(approval_decision_match.group(1)),
                        approve=approve, grant_mode=mode, duration_seconds=duration, reason=reason,
                    )
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "approval request not found"})
                    return
                except Exception:
                    self._send_json(HTTPStatus.CONFLICT, {"error": "Approval decision could not be applied."})
                    return
                self._send_json(HTTPStatus.OK, {"approval": result})
                return
            if route == "/v1/security/grants":
                try:
                    if set(payload) - {"subject_type", "subject_id", "action", "resource", "scope", "expires_in_seconds"}:
                        raise ValueError("Unknown permission grant fields.")
                    subject_type = payload.get("subject_type", "principal")
                    subject_id = payload.get("subject_id")
                    action = payload.get("action")
                    resource = payload.get("resource")
                    scope = payload.get("scope", "global")
                    expiry = payload.get("expires_in_seconds")
                    if not all(isinstance(item, str) and item.strip() for item in (subject_type, subject_id, action, resource, scope)):
                        raise ValueError("subject_type, subject_id, action, resource and scope are required strings.")
                    if expiry is not None and (isinstance(expiry, bool) or not isinstance(expiry, int)):
                        raise ValueError("expires_in_seconds must be an integer or null.")
                    application.create_security_grant(
                        subject_id, action, resource, subject_type=subject_type,
                        scope=scope, expires_in_seconds=expiry,
                    )
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.CONFLICT, {"error": "Permission grant could not be created."})
                    return
                self._send_json(HTTPStatus.CREATED, {"created": True})
                return
            if route == "/v1/organization":
                if set(payload) != {"poles"} or not isinstance(payload.get("poles"), list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request must contain only a 'poles' list."})
                    return
                origin = self.headers.get("Origin")
                if origin:
                    parsed_origin = urlparse(origin)
                    request_host = self.headers.get("Host", "").strip().lower()
                    if (
                        parsed_origin.scheme not in {"http", "https"}
                        or not parsed_origin.netloc
                        or parsed_origin.netloc.lower() != request_host
                    ):
                        self._send_json(HTTPStatus.FORBIDDEN, {"error": "Cross-origin organization management is not allowed."})
                        return
                try:
                    organization = application.save_organization(payload["poles"])
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Organization manifest could not be saved."})
                    return
                self._send_json(HTTPStatus.OK, organization)
                return

            if route == "/v1/memories":
                try:
                    memory = application.remember_user_memory(payload)
                except (ApiValidationError, TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Valko memory save error: {exc}"})
                    return
                self._send_json(HTTPStatus.CREATED, {"memory": memory})
                return

            if route == "/v1/voice/synthesize":
                options = {key: value for key, value in payload.items() if key != "text"}
                if (
                    "text" not in payload
                    or not set(options) <= {"voice", "language"}
                    or not all(isinstance(value, str) for value in options.values())
                ):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request must contain text, and optionally voice and language."})
                    return
                try:
                    audio = application.synthesize_local_speech(payload["text"], **options)
                except LocalVoiceInputError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except LocalVoiceNotConfiguredError:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Local speech synthesis is not configured; no engine or model was downloaded."})
                    return
                except TimeoutError:
                    self._send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": "Local speech synthesis timed out."})
                    return
                except LocalVoiceExecutionError:
                    self._send_json(HTTPStatus.BAD_GATEWAY, {"error": "Local speech synthesis failed; check the installed engine and voice model locally."})
                    return
                self._send_audio(audio)
                return

            if "application/x-ndjson" in self.headers.get("Accept", ""):
                self._stream_answer(payload)
                return
            output = asyncio.run(application.handle_request(payload))
            if output.success:
                status = HTTPStatus.OK
            elif output.metadata.get("error_type") == "cancelled":
                status = HTTPStatus.CONFLICT
            elif output.metadata.get("error_type") == "validation":
                status = HTTPStatus.BAD_REQUEST
            elif output.metadata.get("error_type") == "authorization":
                status = HTTPStatus.FORBIDDEN
            else:
                status = HTTPStatus.INTERNAL_SERVER_ERROR
            self._send_json(status, _output_dict(output))

        def do_PUT(self) -> None:  # noqa: N802
            if self._reject_untrusted_request():
                return
            route = urlparse(self.path).path
            if route not in {"/v1/agents/manage", "/v1/tools/manage"}:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            managing_tools = route == "/v1/tools/manage"
            allowed = application.custom_tools_allowed() if managing_tools else application.custom_agents_allowed()
            if not allowed:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local manifest management is available only on loopback."})
                return
            if managing_tools and not self._trusted_loopback_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Custom tool management requires a same-origin loopback request."})
                return
            origin = self.headers.get("Origin")
            if origin:
                parsed_origin = urlparse(origin)
                request_host = self.headers.get("Host", "").strip().lower()
                if (
                    parsed_origin.scheme not in {"http", "https"}
                    or not parsed_origin.netloc
                    or parsed_origin.netloc.lower() != request_host
                ):
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Cross-origin manifest management is not allowed."})
                    return
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self._send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Content-Type must be application/json."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content-Length must be an integer."})
                return
            if length <= 0:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "request body is empty"})
                return
            maximum = MAX_CUSTOM_AGENT_MANIFEST_BYTES
            if length > maximum:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Manifest exceeds the size limit."})
                return
            raw_body = self.rfile.read(length)
            if len(raw_body) != length:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "request body ended before Content-Length."})
                return
            try:
                payload = json.loads(raw_body.decode("utf-8"))
                key = "tools" if managing_tools else "agents"
                if not isinstance(payload, dict) or set(payload) != {key}:
                    raise ValueError(f"request body must contain only a '{key}' list")
                if managing_tools:
                    profiles = application.save_custom_tool_profiles(payload.get(key))
                else:
                    profiles = application.save_custom_agent_profiles(payload.get(key))
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except Exception:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Local manifest could not be saved."})
                return
            if managing_tools:
                self._send_json(HTTPStatus.OK, {"tools": profiles, "restart_required": True})
            else:
                self._send_json(HTTPStatus.OK, {"agents": profiles})

        def do_DELETE(self) -> None:  # noqa: N802
            if self._reject_untrusted_request():
                return
            parsed = urlparse(self.path)
            if parsed.path.startswith("/v1/models/"):
                self._handle_models(parsed.path)
                return
            if parsed.path.startswith("/v1/tasks/"):
                self._handle_tasks(parsed.path)
                return
            if parsed.path.startswith("/v1/skills/"):
                self._handle_skills(parsed.path)
                return
            if parsed.path == "/v1/security/grants":
                if not self._trusted_loopback_request() or not application.security_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Permission revocation requires a same-origin loopback request."})
                    return
                query = parse_qs(parsed.query)
                subject_type = query.get("subject_type", ["principal"])[0]
                subject_id = query.get("subject_id", [""])[0]
                action = query.get("action", [""])[0]
                resource = query.get("resource", [""])[0]
                scope = query.get("scope", ["global"])[0]
                try:
                    application.revoke_security_grant(
                        subject_id, action, resource, subject_type=subject_type, scope=scope,
                    )
                except (TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.CONFLICT, {"error": "Permission revocation could not be applied."})
                    return
                self._send_json(HTTPStatus.OK, {"revoked": True})
                return
            session_match = re.fullmatch(r"/v1/sessions/([^/]+)", parsed.path)
            if session_match is not None:
                if not application.session_management_allowed():
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Session deletion is available only on loopback."})
                    return
                session_id = unquote(session_match.group(1))
                try:
                    deleted_count = asyncio.run(application.delete_session(session_id))
                except (ApiValidationError, TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Session deletion failed."})
                    return
                self._send_json(HTTPStatus.OK, {"session_id": session_id, "deleted_count": deleted_count})
                return

            prefix = "/v1/memories/"
            if parsed.path != "/v1/memories" and not parsed.path.startswith(prefix):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return
            if not application.memory_management_allowed():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "User memory management is available only on loopback."})
                return
            query = parse_qs(parsed.query)
            if parsed.path == "/v1/memories":
                if query.get("confirm", [""])[0].casefold() != "true":
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Bulk memory deletion requires confirm=true."},
                    )
                    return
                scope = query.get("scope", [""])[0].casefold()
                if scope not in {"project", "profile"}:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Bulk memory deletion requires scope=project or scope=profile."},
                    )
                    return
                user_id = query.get("user_id", [""])[0]
                project_id = query.get("project_id", [None])[0]
                if scope == "project" and not project_id:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "scope=project requires a non-empty project_id."},
                    )
                    return
                if scope == "profile" and project_id:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "scope=profile must not include project_id."},
                    )
                    return
                if scope == "profile":
                    project_id = None
                try:
                    deleted_count = application.forget_all_user_memories(user_id, project_id)
                except (ApiValidationError, TypeError, ValueError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                except PermissionError as exc:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Valko memory deletion error: {exc}"})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {"deleted_count": deleted_count, "user_id": user_id, "project_id": project_id},
                )
                return

            memory_id = unquote(parsed.path[len(prefix):]).strip("/")
            user_id = query.get("user_id", [""])[0]
            project_id = query.get("project_id", [None])[0]
            try:
                deleted = application.forget_user_memory(memory_id, user_id, project_id)
            except (ApiValidationError, TypeError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except PermissionError as exc:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": str(exc)})
                return
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Valko memory deletion error: {exc}"})
                return
            if not deleted:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "memory not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True})

        def log_message(self, format: str, *args: Any) -> None:
            return

    return ApiHandler


class _JarvisHTTPServer(ThreadingHTTPServer):
    """HTTP server that closes its process-scoped application services."""

    # On Windows, SO_REUSEADDR lets two servers listen on the same port: an old
    # JARVIS would keep answering while the new one starts without any error.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def __init__(self, address, handler, application: ApiApplication) -> None:
        self.application = application
        super().__init__(address, handler)

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            self.application.close()


def create_server(
    host: str | None = None,
    port: int | None = None,
    *,
    application: ApiApplication | None = None,
) -> ThreadingHTTPServer:
    """Create a local HTTP server for the JARVIS browser/API interface."""
    resolved_host = bind_host() if host is None else host
    resolved_port = bind_port() if port is None else port
    app = application or ApiApplication(memory_api_host=resolved_host)
    app.configure_memory_api_host(resolved_host)
    try:
        preload()
        app.start()
        return _JarvisHTTPServer((resolved_host, resolved_port), make_handler(app), app)
    except BaseException:
        app.close()
        raise


def main(argv: list[str] | None = None) -> int:
    """Run the local JARVIS HTTP API server."""
    import argparse

    parser = argparse.ArgumentParser(prog="jarvis-api", description="Valko HTTP API.")
    parser.add_argument("--host", default=bind_host(), help="Bind address (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=bind_port(), help="TCP port (default: 8080).")
    args = parser.parse_args(argv)

    try:
        server = create_server(args.host, args.port)
    except OSError as exc:
        print(f"Valko error: impossible d'écouter sur {args.host}:{args.port} ({exc.strerror or exc}).")
        return 1
    print(f"Valko API listening on http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


__all__ = [
    "ApiApplication",
    "ApiValidationError",
    "INTERFACE_ID",
    "build_input",
    "build_request",
    "create_server",
    "make_handler",
    "main",
]
