"""Request-processing pipeline for the first operational JARVIS."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable

from jarvis.agents import OperationalAgent, create_first_operational_agent
from jarvis.core import (
    build_organization,
    load_custom_agent_definitions,
    load_organization_manifest,
)
from jarvis.core.run_control import RunCancelled, current_run
from jarvis.interfaces.contracts import InterfaceInput, InterfaceOutput
from jarvis.integrations import ToolEnvironment, build_tool_environment
from jarvis.memory import OperationalMemory, SQLiteMemoryRetriever, SQLiteMemoryStore, UserContextMemory
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.runtime import data_dir
from jarvis.personality import profile_from_preferences
from jarvis.intelligence import model_usage_for_selection


def register_declared_agents(
    orchestrator: JarvisOrchestrator,
    *,
    model: str = "",
    activate_custom: bool = False,
) -> OperationalAgent:
    """Register the built-in agent and every enabled custom profile.

    Orchestrators are request-scoped, so each entry point that executes work must
    declare the agents again. This never grants a permission.
    """
    operational_agent = create_first_operational_agent(orchestrator, model=model)
    operational_agent.prepare()
    for custom_agent in load_custom_agent_definitions():
        if not orchestrator.registry.contains(custom_agent.id):
            orchestrator.register_agent(custom_agent)
        if activate_custom and not orchestrator.lifecycle.is_active(custom_agent.id):
            orchestrator.lifecycle.activate(custom_agent.id)
    return operational_agent


@dataclass(slots=True)
class ProcessingPipeline:
    """Translate an interface request into one controlled orchestration call."""

    interface_id: str
    orchestrator_factory: Callable[[], JarvisOrchestrator] = JarvisOrchestrator
    memory: OperationalMemory | None = None
    user_context: UserContextMemory | None = None
    tool_environment: ToolEnvironment | None = None
    _owns_memory: bool = field(init=False, default=False, repr=False)
    _owns_user_context: bool = field(init=False, default=False, repr=False)

    def __post_init__(self) -> None:
        self._owns_memory = self.memory is None
        self._owns_user_context = self.user_context is None
        if self.memory is None:
            memory_path = data_dir() / "memory.sqlite3"
            self.memory = OperationalMemory(SQLiteMemoryStore(memory_path), SQLiteMemoryRetriever(memory_path))
        if self.user_context is None:
            memory_path = data_dir() / "memory.sqlite3"
            self.user_context = UserContextMemory(SQLiteMemoryStore(memory_path), SQLiteMemoryRetriever(memory_path))

    def build_request(self, value: InterfaceInput) -> OrchestrationRequest:
        message = value.payload.get("message")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("message must be a non-empty string")
        model = value.payload.get("model", "")
        if not isinstance(model, str):
            raise TypeError("model must be a string")
        model_selection_id = value.payload.get("model_selection_id")
        if model_selection_id is not None:
            if not isinstance(model_selection_id, str) or not model_selection_id.strip():
                raise ValueError("model_selection_id must be a non-empty string or None")
            if model.strip():
                raise ValueError("model and model_selection_id are mutually exclusive")
        model_usage = model_usage_for_selection(model_selection_id) if model_selection_id else None
        task_id = value.payload.get("task_id")
        if task_id is not None and not isinstance(task_id, str):
            raise TypeError("task_id must be a string or None")
        agent_id = value.payload.get("agent_id")
        if agent_id is not None and (
            not isinstance(agent_id, str) or not agent_id.strip()
        ):
            raise ValueError("agent_id must be a non-empty string or None")
        return OrchestrationRequest(
            message=message,
            model=model,
            session_id=value.session_id,
            task_id=task_id,
            agent_id=agent_id,
            correlation_id=value.correlation_id,
            user_id=value.user_id,
            project_id=value.project_id,
            planning=value.payload.get("planning") if "planning" in value.payload else None,
            personality_profile=profile_from_preferences(value.payload.get("preferences")),
            model_usage=model_usage,
        )

    async def process(self, value: InterfaceInput) -> InterfaceOutput:
        """Run the request through the operational agent, memory, capability and persistence."""
        if value.interface_id != self.interface_id:
            raise ValueError(
                f"unexpected interface_id: {value.interface_id!r}; expected {self.interface_id!r}"
            )

        try:
            request = self.build_request(value)
            orchestrator = self.orchestrator_factory()
            if isinstance(orchestrator, JarvisOrchestrator):
                tool_environment = self.tool_environment
                if tool_environment is None:
                    workspace = os.getenv("JARVIS_WORKSPACE", str(data_dir() / "workspace"))
                    allowed_hosts = {
                        item.strip().lower()
                        for item in os.getenv("JARVIS_TOOL_ALLOWED_HOSTS", "").split(",")
                        if item.strip()
                    }
                    allowed_repositories = {
                        item.strip()
                        for item in os.getenv("JARVIS_TOOL_ALLOWED_GITHUB_REPOSITORIES", "").split(",")
                        if item.strip()
                    }
                    tool_environment = build_tool_environment(
                        filesystem_root=workspace,
                        web_allowed_hosts=allowed_hosts,
                        github_allowed_repositories=allowed_repositories,
                        security_controller=orchestrator.security_controller,
                    )
                orchestrator.register_tool_environment(tool_environment)

            assert self.memory is not None
            memory_context = self.memory.build_context(
                request.session_id, request.message, limit=request.memory_limit
            )

            user_context = ""
            if value.user_id:
                assert self.user_context is not None
                user_context = self.user_context.build_context(
                    request.message,
                    user_id=value.user_id,
                    project_id=value.project_id,
                    limit=request.memory_limit,
                )
            combined_context = "\n".join(part for part in (user_context, memory_context) if part)

            if not isinstance(orchestrator, JarvisOrchestrator):
                operational_agent = create_first_operational_agent(orchestrator, model=request.model)
            else:
                # Prepare the built-in agent first so organization membership can
                # safely reference it. Custom profiles are registered as agent
                # definitions only; this does not grant capability permissions.
                operational_agent = register_declared_agents(orchestrator, model=request.model)
                manifest = load_organization_manifest()
                orchestrator.organization.organization = build_organization(manifest)
                for pole_data in manifest["poles"]:
                    for team_data in pole_data["teams"]:
                        for agent_id in team_data["agent_ids"]:
                            if not orchestrator.registry.contains(agent_id):
                                raise ValueError(
                                    f"L'agent '{agent_id}' référencé par l'organisation "
                                    "est absent, désactivé ou invalide."
                                )
                            orchestrator.assignment.assign(
                                agent_id, pole_data["id"], team_data["id"]
                            )

            selected_custom_agent = None
            if request.agent_id and request.agent_id.startswith("custom/"):
                selected_custom_agent = next(
                    (
                        agent for agent in load_custom_agent_definitions()
                        if agent.id == request.agent_id
                    ),
                    None,
                )
                if selected_custom_agent is None:
                    raise ValueError(
                        f"L'agent personnalisé '{request.agent_id}' est absent, désactivé ou invalide."
                    )
            if combined_context:
                injector = _StaticMemoryContextInjector(combined_context)
                if hasattr(orchestrator, "memory_context_injector"):
                    orchestrator.memory_context_injector = injector
                elif isinstance(orchestrator, JarvisOrchestrator):
                    orchestrator.memory_context_injector = injector

            if isinstance(orchestrator, JarvisOrchestrator):
                operational_agent.prepare()
                if selected_custom_agent is not None:
                    if not orchestrator.registry.contains(selected_custom_agent.id):
                        orchestrator.register_agent(selected_custom_agent)
                    if not orchestrator.lifecycle.is_active(selected_custom_agent.id):
                        orchestrator.lifecycle.activate(selected_custom_agent.id)
                response = await orchestrator.run(request)
                response = operational_agent.execute_capability(response)
            else:
                if hasattr(orchestrator, "register_agent"):
                    orchestrator.register_agent(operational_agent.definition)
                    if selected_custom_agent is not None:
                        orchestrator.register_agent(selected_custom_agent)
                response = await orchestrator.run(request)

            self.memory.remember_exchange(request.session_id, value.payload["message"], response)
        except Exception as exc:
            return InterfaceOutput(
                interface_id=value.interface_id,
                payload={},
                request_id=value.request_id,
                correlation_id=value.correlation_id,
                session_id=value.session_id,
                user_id=value.user_id,
                project_id=value.project_id,
                success=False,
                error=str(exc),
                metadata={"error_type": "cancelled" if isinstance(exc, RunCancelled) else "execution"},
            )

        return InterfaceOutput(
            interface_id=value.interface_id,
            payload={"response": response, **_model_used()},
            request_id=value.request_id,
            correlation_id=value.correlation_id,
            session_id=value.session_id,
            user_id=value.user_id,
            project_id=value.project_id,
        )

    def session_history(self, session_id: str | None, *, limit: int = 50) -> list[dict[str, str]]:
        assert self.memory is not None
        return self.memory.session_history(session_id, limit=limit)

    def list_sessions(self, *, limit: int = 100) -> list[dict[str, object]]:
        assert self.memory is not None
        return self.memory.list_sessions(limit=limit)

    def close(self) -> None:
        if self._owns_memory and self.memory is not None:
            self.memory.close()
        if self._owns_user_context and self.user_context is not None:
            if self.memory is None or self.user_context.store is not self.memory.store or not self._owns_memory:
                close = getattr(self.user_context, "close", None)
                if callable(close):
                    close()


def _model_used() -> dict[str, object]:
    """Describe the model that answered, when the runtime reported it."""
    run = current_run()
    if run is None or run.answered_by is None:
        return {}
    replaced = {"replaces": run.replaced_model} if run.replaced_model else {}
    return {"model": run.answered_by | replaced}


class _StaticMemoryContextInjector:
    """Minimal adapter that exposes already-resolved operational context."""

    def __init__(self, text: str) -> None:
        self.text = text

    def build_context(self, query: str, *, limit: int = 5):
        from jarvis.interfaces.memory_context import MemoryContext
        return MemoryContext(query=query, memories=(), text=self.text)


__all__ = ["ProcessingPipeline", "register_declared_agents"]
