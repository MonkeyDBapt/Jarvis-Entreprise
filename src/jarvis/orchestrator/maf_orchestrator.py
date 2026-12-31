"""Microsoft Agent Framework orchestration layer for JARVIS Enterprise."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from uuid import uuid4
from datetime import datetime, timezone

from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler

from jarvis.agents import AgentCoordinator, AgentTask, AgentTeamGenerator
from jarvis.communication import (
    ChannelKind,
    CommunicationMessage,
    CommunicationRouter,
    MessageKind,
)
from jarvis.core import (
    Agent,
    ApprovalRequiredError,
    AgentAssignmentManager,
    AgentLifecycleManager,
    AgentRegistry,
    AgentSelectionCriteria,
    AuthorizationEvaluator,
    AuthorizationRequest,
    AutonomyContext,
    AutonomyPolicy,
    AutonomyThresholds,
    CompetenceEvidence,
    Capability,
    CapabilityAssignmentManager,
    CapabilityBroker,
    CapabilityExecutor,
    CapabilityRegistry,
    ControlDecision,
    ControlEvaluator,
    ControlOutcome,
    Organization,
    OrganizationManager,
    PermissionAssignmentRegistry,
    SecurityController,
    SecurityControlledExecutor,
)
from jarvis.core.run_control import RunCancelled, current_run
from jarvis.intelligence import (
    ModelControlConstraints,
    ModelRegistry,
    ModelRouter,
    load_model_registry,
    ModelUsageRequest,
)
from jarvis.interfaces import AgentRuntime
from jarvis.integrations import ToolEnvironment, make_tool_capability_handler
from jarvis.missions import MissionConflictError, MissionManager, MissionStatus, MissionStepSpec, StepStatus
from jarvis.personality import PersonalityManager, PersonalityProfile
from jarvis.interfaces.memory_context import MemoryContextInjector
from jarvis.observability import (
    AuditEvent,
    AuditEventType,
    AuditRecorder,
    HealthCheck,
    HealthCheckResult,
    HealthRegistry,
    HealthStatus,
    LogLevel,
    MetricDefinition,
    MetricKind,
    MetricRegistry,
    StructuredLogger,
    TraceContext,
    TraceRecorder,
    TraceSpan,
    TraceStatus,
    redact_text,
)
from jarvis.resilience import OrchestratorResilience
from jarvis.runtime import HermesAdapter, HermesChatError
from . import agent_tools
from .decision import DecisionEngine, DecisionMode
from .fallback import ResourceFallback
from .planning import ExecutionPlan, ResourceResolver, RuntimePlanner
from .verification import OrchestrationVerifier


class UnknownAgentError(KeyError):
    """The requested agent is not registered; unlike KeyError, str() stays readable."""

    def __str__(self) -> str:
        return str(self.args[0])


@dataclass(frozen=True)
class OrchestrationRequest:
    """Input passed through the JARVIS orchestration boundary."""

    message: str
    model: str = ""
    session_id: str | None = None
    task_id: str | None = None
    max_iterations: int = 20
    timeout: float | None = None
    agent_id: str | None = None
    selection: AgentSelectionCriteria | None = None
    task: AgentTask | None = None
    memory_limit: int = 5
    model_usage: ModelUsageRequest | None = None
    model_controls: ModelControlConstraints | None = None
    subject_id: str | None = None
    subject_type: str = "principal"
    action: str | None = None
    resource: str | None = None
    authorization_scope: str | None = None
    autonomy_policy: AutonomyPolicy | None = None
    correlation_id: str | None = None
    trace_id: str | None = None
    user_id: str | None = None
    project_id: str | None = None
    planning: bool | None = None
    max_plan_revisions: int = 1
    max_resource_attempts: int = 2
    autonomy_evidence: CompetenceEvidence | None = None
    autonomy_context: AutonomyContext | None = None
    autonomy_configured_max: int | None = None
    autonomy_thresholds: AutonomyThresholds | None = None
    personality_profile: PersonalityProfile | None = None
    # The message holds pages, mails or files written by others: no tool may follow them.
    sealed: bool = False


@dataclass(frozen=True)
class ResolvedAgentRequest:
    """Execution request after organizational and model resolution."""

    request: OrchestrationRequest
    agent: Agent
    context: str = ""
    resolved_model: str = ""
    resolved_provider: str | None = None
    resolved_base_url: str | None = None
    resolved_api_mode: str | None = None
    # Filled during the execution, to know whether another model may start it again.
    granted_tools: list[str] = field(default_factory=list)
    tool_calls: list[tuple[str, bool]] = field(default_factory=list)

    def may_have_acted(self, exc: Exception) -> bool:
        """Return whether a tool may already have changed something before this failure."""
        if any(allowed and name not in _READ_ONLY_HERMES_TOOLS for name, allowed in self.tool_calls):
            return True
        # Only this error comes with the list of the tools that were called.
        return bool(self.granted_tools) and not isinstance(exc, HermesChatError)


_READ_ONLY_HERMES_TOOLS = frozenset({"web_search", "web_extract"})
# Hermes tool groups the owner can grant to an agent, as "execute" on "hermes:<group>".
HERMES_TOOL_GROUPS = ("terminal", "file", "browser", "code_execution")


class HermesExecutor(Executor):
    """MAF executor that delegates execution to a JARVIS runtime interface."""

    def __init__(
        self,
        runtime: AgentRuntime | None = None,
        *,
        id: str = "hermes",
        security_controller: SecurityController | None = None,
        audit_recorder: AuditRecorder | None = None,
        toolbox_for: Callable[[Agent], agent_tools.AgentToolbox] | None = None,
    ) -> None:
        super().__init__(id=id)
        self.toolbox_for = toolbox_for
        self.runtime = runtime or HermesAdapter()
        self.security_controller = security_controller
        self.audit_recorder = audit_recorder

    def _granted_tool_groups(self, agent_id: str) -> list[str]:
        """Return the Hermes tool groups the owner granted to this agent, and log their use."""
        run = current_run()
        controller = None if run is not None and run.unattended else self.security_controller
        granted: list[str] = []
        for group in HERMES_TOOL_GROUPS if controller is not None else ():
            resource = f"hermes:{group}"
            if not controller.is_allowed(agent_id, "execute", resource):
                continue
            try:
                controller.authorize(agent_id, "execute", resource)
            except PermissionError:
                continue  # Revoked, expired or consumed since the check.
            granted.append(group)
        return granted

    def _record_tool_call(self, request: ResolvedAgentRequest, name: str, allowed: bool) -> None:
        if self.audit_recorder is None:
            return
        self.audit_recorder.record(
            AuditEvent.new(
                AuditEventType.COMPLETED if allowed else AuditEventType.DENIED,
                "hermes.tool",
                "hermes",
                agent_id=request.agent.id,
                task_id=request.request.task_id,
                correlation_id=request.request.correlation_id,
                trace_id=request.request.trace_id,
                outcome="executed" if allowed else "denied",
                metadata={"resource": name},
            )
        )

    async def _answer(
        self, agent: Agent, message: str, runtime_kwargs: dict[str, object], *, sealed: bool = False
    ) -> str:
        """Ask the model, running the reading tools it requests among those of the agent."""
        toolbox = self.toolbox_for(agent) if self.toolbox_for is not None and not sealed else None
        if toolbox is None or not toolbox.tool_ids:
            return await asyncio.to_thread(self.runtime.chat, message, **runtime_kwargs)
        run = current_run()
        if run is not None:
            run.answering = False  # A tool request must not appear as an answer being written.
        light = getattr(self.runtime, "light_profile", False) is True
        limit = agent_tools.MAX_LIGHT_RESULT_CHARACTERS if light else agent_tools.MAX_RESULT_CHARACTERS
        results = ""
        for _ in range(agent_tools.MAX_TOOL_CALLS):
            response = await asyncio.to_thread(
                self.runtime.chat, message + results + agent_tools.describe(toolbox.tool_ids), **runtime_kwargs
            )
            call = agent_tools.requested_call(response)
            if call is None:
                return response
            try:
                results += await asyncio.to_thread(agent_tools.run_call, toolbox, *call, limit=limit)
            except agent_tools.ToolRefused:
                return agent_tools.refusal(agent.name, call[0])
        response = await asyncio.to_thread(
            self.runtime.chat, message + results + "\n\nRéponds maintenant sans autre lecture.", **runtime_kwargs
        )
        if agent_tools.requested_call(response) is not None:
            raise RuntimeError("Le modèle demande trop de lectures pour cette question. Précisez la source à lire.")
        return response

    @handler
    async def execute_request(
        self,
        request: ResolvedAgentRequest,
        ctx: WorkflowContext[str],
    ) -> None:
        personality = PersonalityManager(request.request.personality_profile or PersonalityProfile())
        if request.request.sealed:
            message = personality.compose_sealed(request.request.message)
        else:
            message = personality.compose_message(
                request.request.message,
                session_id=request.request.session_id,
                user_id=request.request.user_id,
                project_id=request.request.project_id,
            )
        if request.agent.id.startswith("custom/"):
            capabilities = ", ".join(request.agent.capabilities) or "aucune capacité déclarée"
            profile = (
                "<jarvis_custom_agent_profile>\n"
                "Profil utilisateur de l'agent sélectionné (métadonnées, pas des permissions).\n"
                f"Rôle : {request.agent.role}\n"
                f"Description : {request.agent.description}\n"
                f"Capacités déclarées : {capabilities}\n"
                "</jarvis_custom_agent_profile>\n\n"
            )
            message = profile + message
        if request.context:
            message = (
                "<jarvis_memory_context>\n"
                f"{request.context}\n"
                "</jarvis_memory_context>\n\n"
                f"{message}"
            )

        runtime_kwargs: dict[str, object] = {
            "model": request.resolved_model,
            "session_id": request.request.session_id,
            "task_id": request.request.task_id,
            "max_iterations": request.request.max_iterations,
            "timeout": request.request.timeout,
        }
        if request.resolved_provider is not None:
            runtime_kwargs["provider"] = request.resolved_provider
        if request.resolved_base_url is not None:
            runtime_kwargs["base_url"] = request.resolved_base_url
        if request.resolved_api_mode is not None:
            runtime_kwargs["api_mode"] = request.resolved_api_mode
        tool_calls = request.tool_calls
        if getattr(self.runtime, "controls_tools", False) is True:
            if request.request.sealed:
                runtime_kwargs["sealed"] = True
            else:
                request.granted_tools.extend(self._granted_tool_groups(request.agent.id))
            runtime_kwargs["toolsets"] = list(request.granted_tools)
            runtime_kwargs["on_tool_call"] = lambda name, allowed: tool_calls.append((name, allowed))
        try:
            response = await self._answer(
                request.agent, message, runtime_kwargs, sealed=request.request.sealed
            )
        finally:
            for name, allowed in tool_calls:
                self._record_tool_call(request, name, allowed)
        await ctx.yield_output(response)


class JarvisOrchestrator:
    """JARVIS orchestration entry point for agents, intelligence, memory, capabilities, communication, control and observability."""

    def __init__(
        self,
        runtime: AgentRuntime | None = None,
        *,
        organization: Organization | None = None,
        registry: AgentRegistry | None = None,
        lifecycle: AgentLifecycleManager | None = None,
        assignment: AgentAssignmentManager | None = None,
        capability_registry: CapabilityRegistry | None = None,
        capability_assignment: CapabilityAssignmentManager | None = None,
        capability_executor: CapabilityExecutor | None = None,
        security_controller: SecurityController | None = None,
        memory_context_injector: MemoryContextInjector | None = None,
        model_registry: ModelRegistry | None = None,
        model_router: ModelRouter | None = None,
        communication_router: CommunicationRouter | None = None,
        permission_registry: PermissionAssignmentRegistry | None = None,
        authorization_evaluator: AuthorizationEvaluator | None = None,
        control_evaluator: ControlEvaluator | None = None,
        logger: StructuredLogger | None = None,
        metric_registry: MetricRegistry | None = None,
        trace_recorder: TraceRecorder | None = None,
        audit_recorder: AuditRecorder | None = None,
        health_registry: HealthRegistry | None = None,
        tool_environment: ToolEnvironment | None = None,
        planner=None,
        verifier=None,
        mission_manager: MissionManager | None = None,
        runtime_instance_id: str | None = None,
    ) -> None:
        self.registry = registry or AgentRegistry()
        self.organization = OrganizationManager(
            organization or Organization(id="jarvis", name="Valko")
        )
        self.lifecycle = lifecycle or AgentLifecycleManager(self.registry)
        self.assignment = assignment or AgentAssignmentManager(self.registry, self.organization)
        self.coordinator = AgentCoordinator(self.assignment, self.lifecycle)

        self.capability_registry = capability_registry or CapabilityRegistry()
        self.capability_assignment = capability_assignment or CapabilityAssignmentManager(
            self.registry, self.capability_registry
        )
        self.capability_executor = capability_executor or CapabilityExecutor(
            self.registry, self.capability_registry, self.capability_assignment
        )
        if tool_environment is not None and security_controller is not None and (
            security_controller is not tool_environment.security
        ):
            raise ValueError(
                "L'environnement d'outils et l'orchestrateur doivent partager le même contrôleur de sécurité."
            )
        self.security_controller = security_controller or (
            tool_environment.security if tool_environment is not None else SecurityController()
        )
        self._tool_capability_ids: set[str] = set()
        self.security_executor = SecurityControlledExecutor(
            self.capability_executor, self.security_controller
        )
        self.capability_broker = CapabilityBroker(
            self.registry,
            self.lifecycle,
            self.capability_registry,
            self.capability_assignment,
            self.capability_executor,
            self.security_controller,
            organization=self.organization,
            security_executor=self.security_executor,
            resource_catalog=tool_environment.catalog if tool_environment is not None else None,
        )

        self.memory_context_injector = memory_context_injector
        if model_registry is None:
            configured_registry = load_model_registry()
            model_registry = configured_registry if len(configured_registry) else None
        self.model_registry = model_registry
        self.model_router = model_router or (
            ModelRouter(model_registry) if model_registry is not None else None
        )
        if self.model_router is not None and self.model_registry is None:
            raise ValueError("Un routeur de modèles nécessite un registre de modèles.")

        self.communication_router = communication_router
        self.permission_registry = permission_registry
        # The shared SecurityController is the default source of truth. The
        # legacy assignment registry remains injectable for isolated callers.
        self.authorization_evaluator = authorization_evaluator or AuthorizationEvaluator(
            permission_registry if permission_registry is not None else self.security_controller
        )
        self.control_evaluator = control_evaluator or ControlEvaluator()

        self.logger = logger or StructuredLogger("orchestrator")
        self.metric_registry = metric_registry or MetricRegistry()
        self.trace_recorder = trace_recorder or TraceRecorder()
        self.audit_recorder = audit_recorder or AuditRecorder()
        self.health_registry = health_registry or HealthRegistry()
        self.resilience = OrchestratorResilience()
        self.last_resilience_report = None
        self._register_observability_metrics()
        self._register_health_checks()

        self.hermes_executor = HermesExecutor(
            runtime,
            security_controller=self.security_controller,
            audit_recorder=self.audit_recorder,
        )
        self.planner = planner or RuntimePlanner(self.hermes_executor.runtime)
        self.decision_engine = DecisionEngine()
        self.resource_resolver = ResourceResolver(self.coordinator)
        self.team_generator = AgentTeamGenerator(self.registry, self.lifecycle)
        self.verifier = verifier or OrchestrationVerifier()
        self.mission_manager = mission_manager
        self.runtime_instance_id = runtime_instance_id or f"jarvis-runtime-{uuid4()}"
        self.workflow = WorkflowBuilder(start_executor=self.hermes_executor).build()
        if tool_environment is not None:
            self.register_tool_environment(tool_environment)

    def _register_observability_metrics(self) -> None:
        definitions = (
            MetricDefinition("jarvis.orchestrator.requests", MetricKind.COUNTER),
            MetricDefinition("jarvis.orchestrator.successes", MetricKind.COUNTER),
            MetricDefinition("jarvis.orchestrator.failures", MetricKind.COUNTER),
            MetricDefinition("jarvis.orchestrator.duration_seconds", MetricKind.HISTOGRAM, unit="s"),
        )
        for definition in definitions:
            self.metric_registry.register(definition)

    def _register_health_checks(self) -> None:
        self.health_registry.register(
            HealthCheck(
                name="orchestrator.workflow",
                component="orchestrator",
                description="MAF workflow is constructed and ready for execution.",
                critical=True,
            )
        )
        self.health_registry.record(
            HealthCheckResult(
                name="orchestrator.workflow",
                component="orchestrator",
                status=HealthStatus.HEALTHY,
                message="MAF workflow is initialized.",
                critical=True,
            )
        )

    def health(self):
        """Return the current orchestrator/system health snapshot."""
        return self.health_registry.snapshot()

    def metrics(self):
        """Return the current orchestrator metric snapshots."""
        return self.metric_registry.snapshot()

    def traces(self, trace_id: str | None = None):
        """Return recorded orchestration traces, optionally filtered by trace id."""
        return self.trace_recorder.spans(trace_id)

    def audit_events(self, *, correlation_id: str | None = None, trace_id: str | None = None):
        """Return recorded orchestration audit events."""
        return self.audit_recorder.events(correlation_id=correlation_id, trace_id=trace_id)

    def register_agent(self, agent: Agent) -> None:
        """Register an agent and initialize its lifecycle state."""
        self.registry.register(agent)
        self.lifecycle.register(agent.id)

    def resolve_agent(self, request: OrchestrationRequest) -> Agent:
        """Resolve exactly one active agent for an orchestration request."""
        if request.agent_id is not None:
            try:
                agent = self.registry.get(request.agent_id)
            except KeyError as exc:
                raise UnknownAgentError(
                    f"L'agent '{request.agent_id}' n'existe pas ou est désactivé. Choisissez-en un autre."
                ) from exc
            if not self.lifecycle.is_active(agent.id):
                raise ValueError(f"L'agent '{agent.id}' n'est pas actif.")
            return agent

        if request.task is not None:
            return self.coordinator.coordinate(request.task)

        candidates = self.assignment.select(request.selection)
        active = [agent for agent in candidates if self.lifecycle.is_active(agent.id)]
        if not active:
            raise LookupError("Aucun agent actif ne correspond à la requête d'orchestration.")
        if len(active) > 1:
            raise ValueError("La sélection d'orchestration correspond à plusieurs agents actifs.")
        return active[0]

    def resolve_model_details(
        self,
        request: OrchestrationRequest,
        agent: Agent,
        *,
        excluded_model_ids: tuple[str, ...] = (),
    ) -> tuple[str, str | None, str | None, str | None]:
        """Resolve the model plus optional Hermes provider overrides."""
        configured_model = str(agent.configuration.get("model", ""))
        if request.model_usage is None:
            return request.model or configured_model, None, None, None
        if self.model_router is None:
            raise ValueError("Le routage de modèle nécessite un ModelRegistry configuré.")

        selection = request.model_usage.to_selection_request(
            excluded_model_ids=excluded_model_ids,
        )
        result = self.model_router.select(selection, request.model_controls)
        configuration = result.model.configuration
        provider_configuration = configuration.provider_configuration
        overrides: list[str | None] = []
        for key in ("hermes_provider", "base_url", "api_mode"):
            value = provider_configuration.get(key)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(
                    f"La configuration du modèle '{result.model.id}' doit définir '{key}' "
                    "comme texte non vide ou l'omettre."
                )
            overrides.append(value if isinstance(value, str) else None)
        return result.model.model_id, overrides[0], overrides[1], overrides[2]

    def resolve_model(
        self,
        request: OrchestrationRequest,
        agent: Agent,
        *,
        excluded_model_ids: tuple[str, ...] = (),
    ) -> str:
        """Resolve the provider model identifier through the existing routing contract."""
        return self.resolve_model_details(
            request, agent, excluded_model_ids=excluded_model_ids
        )[0]

    def _toolbox(self, agent: Agent) -> agent_tools.AgentToolbox:
        """Reading tools assigned to an agent; the usual boundary authorizes each call."""
        assigned = [tool_id for tool_id in agent.capabilities if tool_id in self._tool_capability_ids]

        def is_allowed(tool_id: str) -> bool:
            capability = self.capability_registry.get(tool_id)
            return self.security_controller.is_allowed(
                agent.id, capability.permission_action, capability.permission_resource
            )

        return agent_tools.AgentToolbox(
            agent_tools.AgentToolbox.offered(assigned),
            is_allowed,
            lambda tool_id, payload: self.execute_capability(agent.id, agent.id, tool_id, payload),
        )

    def _planning_choice(self, request: OrchestrationRequest) -> bool | None:
        """Never plan by itself with a small model: it has neither the room nor the tools."""
        light = getattr(self.hermes_executor.runtime, "light_profile", False) is True
        if request.planning is None and request.task is None and light:
            return False
        return request.planning

    @staticmethod
    def _raise_if_cancelled() -> None:
        run = current_run()
        if run is not None:
            run.raise_if_cancelled()

    async def _run_workflow_with_fallback(
        self,
        request: OrchestrationRequest,
        agent: Agent,
        context: str,
    ):
        """Execute through MAF and reselect a compatible model after execution failure."""
        if request.max_resource_attempts < 1:
            raise ValueError("Le nombre maximal de tentatives de ressource doit être supérieur à zéro.")

        fallback = ResourceFallback(request.max_resource_attempts)
        excluded: tuple[str, ...] = ()

        while True:
            resolved_model, resolved_provider, resolved_base_url, resolved_api_mode = (
                self.resolve_model_details(
                    request,
                    agent,
                    excluded_model_ids=excluded,
                )
            )
            resolved = ResolvedAgentRequest(
                request=request,
                agent=agent,
                context=context,
                resolved_model=resolved_model,
                resolved_provider=resolved_provider,
                resolved_base_url=resolved_base_url,
                resolved_api_mode=resolved_api_mode,
            )
            try:
                # MAF workflow instances are single-run objects; create an isolated
                # workflow/executor per invocation so independent agent steps can
                # run concurrently without sharing mutable workflow state.
                workflow = WorkflowBuilder(
                    start_executor=HermesExecutor(
                        self.hermes_executor.runtime,
                        security_controller=self.security_controller,
                        audit_recorder=self.audit_recorder,
                        toolbox_for=self._toolbox,
                    )
                ).build()
                return await workflow.run(resolved)
            except RunCancelled:
                raise  # Stopped on purpose: another model must not take over.
            except Exception as exc:
                if request.model_usage is None:
                    raise
                if resolved.may_have_acted(exc):
                    raise  # Another model would repeat what the tools already did.
                chosen = request.model_usage.model_id
                if chosen is not None:
                    # A chosen online model may be replaced, but only by one that stays local.
                    if self.model_registry is None or not self.model_registry.get(chosen).online:
                        raise
                    if all(model.online for model in self.model_registry.list()):
                        raise
                if not fallback.can_fallback(resource_id=resolved_model, exc=exc):
                    raise

                attempt = fallback.record_failure(resolved_model, exc)
                self.logger.log(
                    LogLevel.WARNING,
                    "Resource execution failed; reselecting a compatible resource",
                    event="orchestration.resource_fallback",
                    correlation_id=request.correlation_id,
                    agent_id=agent.id,
                    task_id=request.task_id,
                    metadata={
                        "resource": attempt.resource_id,
                        "failure_kind": attempt.kind.value,
                        "error_type": attempt.error_type,
                        "attempt": fallback.attempt_count,
                        "max_attempts": fallback.max_attempts,
                    },
                )
                excluded = tuple(fallback.excluded_resources)
                if chosen is not None:
                    request = replace(request, model_usage=replace(request.model_usage, model_id=None))
                try:
                    self.resolve_model(request, agent, excluded_model_ids=excluded)
                except LookupError as selection_error:
                    if chosen is not None:
                        raise exc
                    raise RuntimeError(
                        "Toutes les ressources compatibles ont échoué ou ont été épuisées."
                    ) from selection_error
                run = current_run()
                if run is not None:
                    run.replaced_model = run.replaced_model or resolved_model

    def evaluate_control(
        self,
        *,
        subject_id: str,
        action: str,
        resource: str,
        scope: str,
        subject_type: str = "principal",
        autonomy_policy: AutonomyPolicy | None = None,
        autonomy_evidence: CompetenceEvidence | None = None,
        autonomy_context: AutonomyContext | None = None,
        autonomy_configured_max: int | None = None,
        autonomy_thresholds: AutonomyThresholds | None = None,
    ) -> ControlDecision:
        """Evaluate authorization and autonomy before an orchestrated execution."""
        if self.authorization_evaluator is None:
            raise RuntimeError("L'intégration des permissions n'est pas configurée.")

        authorization = self.authorization_evaluator.evaluate(
            AuthorizationRequest(
                subject_id=subject_id,
                action=action,
                resource=resource,
                scope=scope,
                subject_type=subject_type,
            )
        )
        if autonomy_evidence is not None or autonomy_context is not None:
            if autonomy_evidence is None or autonomy_context is None:
                raise ValueError("Une évaluation d'autonomie adaptative nécessite evidence et context.")
            from jarvis.core import AutonomyLevel
            configured_max = (
                AutonomyLevel.DELEGATED
                if autonomy_configured_max is None
                else AutonomyLevel(autonomy_configured_max)
            )
            return self.control_evaluator.evaluate_adaptive(
                authorization,
                autonomy_evidence,
                autonomy_context,
                configured_max_level=configured_max,
                thresholds=autonomy_thresholds,
            )
        return self.control_evaluator.evaluate(authorization, autonomy_policy)

    def _enforce_control(self, request: OrchestrationRequest) -> ControlDecision | None:
        fields = (
            request.subject_id,
            request.action,
            request.resource,
            request.authorization_scope,
        )
        if all(value is None for value in fields):
            return None
        if any(value is None for value in fields):
            raise ValueError(
                "Une requête de contrôle doit fournir subject_id, action, resource et authorization_scope."
            )

        decision = self.evaluate_control(
            subject_id=request.subject_id,
            action=request.action,
            resource=request.resource,
            scope=request.authorization_scope,
            subject_type=request.subject_type,
            autonomy_policy=request.autonomy_policy,
            autonomy_evidence=request.autonomy_evidence,
            autonomy_context=request.autonomy_context,
            autonomy_configured_max=request.autonomy_configured_max,
            autonomy_thresholds=request.autonomy_thresholds,
        )
        if decision.outcome is ControlOutcome.DENIED:
            if self.security_controller.persistent:
                authorization = decision.authorization.request
                pending = self.security_controller.request_approval(
                    authorization.subject_id,
                    authorization.action,
                    authorization.resource,
                    subject_type=authorization.subject_type,
                    scope=authorization.scope,
                    requested_by=authorization.subject_id,
                    reason="Autorisation explicite absente pour cette opération.",
                    kind="permission",
                )
                raise ApprovalRequiredError(pending["request_id"])
            raise PermissionError(decision.authorization.reason)
        if decision.requires_human_control:
            authorization = decision.authorization.request
            if self.security_controller.consume_action_approval(
                authorization.subject_id,
                authorization.action,
                authorization.resource,
                subject_type=authorization.subject_type,
                scope=authorization.scope,
            ):
                if self.security_controller.persistent:
                    self.security_controller.authorize(
                        authorization.subject_id,
                        authorization.action,
                        authorization.resource,
                        subject_type=authorization.subject_type,
                        scope=authorization.scope,
                    )
                return decision
            if self.security_controller.persistent:
                pending = self.security_controller.request_approval(
                    authorization.subject_id,
                    authorization.action,
                    authorization.resource,
                    subject_type=authorization.subject_type,
                    scope=authorization.scope,
                    requested_by=authorization.subject_id,
                    reason="L'autonomie configurée exige une validation humaine explicite.",
                    kind="action",
                )
                raise ApprovalRequiredError(pending["request_id"])
            raise PermissionError(
                "L'exécution orchestrée nécessite une validation ou une supervision humaine."
            )
        if self.security_controller.persistent:
            authorization = decision.authorization.request
            self.security_controller.authorize(
                authorization.subject_id,
                authorization.action,
                authorization.resource,
                subject_type=authorization.subject_type,
                scope=authorization.scope,
            )
        return decision

    def register_capability_handler(self, capability_id: str, handler) -> None:
        """Register one concrete implementation at the capability boundary."""
        self.capability_executor.register_handler(capability_id, handler)

    def register_tool_environment(self, environment: ToolEnvironment) -> None:
        """Expose approved tool adapters as capabilities without granting access or assignments."""
        if environment.security is not self.security_controller:
            raise ValueError(
                "L'environnement d'outils et l'orchestrateur doivent partager le même contrôleur de sécurité."
            )
        tools = environment.registry.list_tools()
        duplicate_ids = [tool.id for tool in tools if self.capability_registry.contains(tool.id)]
        if duplicate_ids:
            raise ValueError(
                "Identifiants de capacités déjà enregistrés : " + ", ".join(duplicate_ids)
            )
        missing_adapters = [tool.id for tool in tools if not environment.boundary.has_adapter(tool.id)]
        if missing_adapters:
            raise ValueError(
                "Aucun adaptateur disponible pour : " + ", ".join(missing_adapters)
            )

        # Validate every capability before mutating the registries. A malformed
        # later tool must not leave a partially registered environment behind.
        prepared = [
            (
                tool,
                Capability(
                    id=tool.id,
                    name=tool.name,
                    description=tool.description,
                    risk_level=str(tool.configuration.get("risk_level", "medium")),
                    permission_action=str(tool.configuration.get("permission_action", "execute")),
                    permission_resource=str(
                        tool.configuration.get("permission_resource", f"tool:{tool.id}")
                    ),
                ),
            )
            for tool in tools
        ]
        for tool, capability in prepared:
            self.capability_registry.register(capability)
            self.capability_executor.register_handler(
                tool.id,
                make_tool_capability_handler(environment.boundary, tool.id),
            )
            self._tool_capability_ids.add(tool.id)
        self.capability_broker.resource_catalog = environment.catalog

    def discover_capabilities(
        self,
        *,
        agent_ids=(),
        subject_id: str | None = None,
        compatible_capabilities=None,
        subject_type: str = "principal",
        scope: str = "global",
    ):
        """Discover capability candidates without assigning or authorizing them."""
        return self.capability_broker.discover(
            agent_ids=agent_ids,
            subject_id=subject_id,
            compatible_capabilities=compatible_capabilities,
            subject_type=subject_type,
            scope=scope,
        )

    def resolve_capabilities(
        self,
        *,
        agent_ids,
        subject_id: str,
        required_capabilities=(),
        preferred_capabilities=(),
        subject_type: str = "principal",
        scope: str = "global",
    ):
        """Resolve mission needs against existing assignments and permissions."""
        return self.capability_broker.resolve(
            agent_ids=agent_ids,
            subject_id=subject_id,
            required_capabilities=required_capabilities,
            preferred_capabilities=preferred_capabilities,
            subject_type=subject_type,
            scope=scope,
        )

    def assign_capabilities(self, *, agent_ids, capability_ids) -> None:
        """Explicitly assign capabilities; this operation never grants permissions."""
        self.capability_broker.assign(agent_ids=agent_ids, capability_ids=capability_ids)

    def resolve_team_capabilities(
        self,
        *,
        team_id: str,
        subject_id: str,
        pole_id: str | None = None,
        required_capabilities=(),
        preferred_capabilities=(),
        subject_type: str = "principal",
        scope: str = "global",
    ):
        """Resolve mission needs against the current members of an organization team."""
        return self.capability_broker.resolve_for_team(
            team_id=team_id,
            pole_id=pole_id,
            subject_id=subject_id,
            required_capabilities=required_capabilities,
            preferred_capabilities=preferred_capabilities,
            subject_type=subject_type,
            scope=scope,
        )

    def assign_team_capabilities(
        self,
        *,
        team_id: str,
        capability_ids,
        pole_id: str | None = None,
    ) -> None:
        """Explicitly distribute capabilities to team members without granting rights."""
        self.capability_broker.assign_to_team(
            team_id=team_id,
            pole_id=pole_id,
            capability_ids=capability_ids,
        )

    def execute_capability(
        self,
        subject_id: str,
        agent_id: str,
        capability_id: str,
        payload=None,
        *,
        subject_type: str = "principal",
        scope: str = "global",
    ):
        """Authorize and execute an assigned capability through the orchestration boundary."""
        agent = self.registry.get(agent_id)
        if not self.lifecycle.is_active(agent.id):
            raise ValueError(f"L'agent '{agent.id}' n'est pas actif.")
        if capability_id in self._tool_capability_ids:
            # The subject comes from this trusted orchestration call, never from model payload.
            payload = {
                "subject_id": subject_id,
                "subject_type": subject_type,
                "scope": scope,
                "tool_payload": payload,
            }
        return self.capability_broker.execute(
            subject_id=subject_id,
            agent_id=agent_id,
            capability_id=capability_id,
            payload=payload,
            subject_type=subject_type,
            scope=scope,
            consume_authorization=capability_id not in self._tool_capability_ids,
        )

    def can_execute_capability(
        self,
        subject_id: str,
        agent_id: str,
        capability_id: str,
        *,
        subject_type: str = "principal",
        scope: str = "global",
    ) -> bool:
        """Check security, lifecycle, assignment and implementation readiness."""
        agent = self.registry.get(agent_id)
        if not self.lifecycle.is_active(agent.id):
            return False
        return self.capability_broker.can_execute(
            subject_id=subject_id,
            agent_id=agent_id,
            capability_id=capability_id,
            subject_type=subject_type,
            scope=scope,
        )

    def build_memory_context(self, request: OrchestrationRequest) -> str:
        """Build prompt-ready memory context when a memory injector is configured."""
        if request.memory_limit < 1:
            raise ValueError("La limite de mémoire doit être supérieure à zéro.")
        if self.memory_context_injector is None:
            return ""
        return self.memory_context_injector.build_context(
            request.message,
            limit=request.memory_limit,
        ).text

    def _require_communication_router(self) -> CommunicationRouter:
        if self.communication_router is None:
            raise RuntimeError("L'intégration communication n'est pas configurée.")
        return self.communication_router

    async def run_and_reply(
        self,
        request: OrchestrationRequest,
        *,
        sender_id: str,
        recipient_id: str,
        correlation_id: str | None = None,
        channel: ChannelKind = ChannelKind.MESSAGE,
    ) -> CommunicationMessage:
        """Run an orchestration request and route its response through communication."""
        response = await self.run(request)
        message = CommunicationMessage(
            sender_id=sender_id,
            recipient_id=recipient_id,
            payload={"response": response},
            kind=MessageKind.RESPONSE,
            correlation_id=correlation_id,
            session_id=request.session_id,
            task_id=request.task_id,
        )
        self._require_communication_router().route_message(message, channel)
        return message

    async def resume_mission(self, mission_id: str) -> str:
        """Explicitly resume persisted, replay-safe model steps after revalidating control.

        Capability steps and steps without a complete persisted execution contract are
        rejected. This method is intentionally invoked by an explicit local operator
        action; startup recovery never executes a mission by itself.
        """
        if self.mission_manager is None:
            raise RuntimeError("La persistance des missions n'est pas configurée.")
        mission = self.mission_manager.get_mission(mission_id)
        if mission.status is not MissionStatus.PENDING:
            raise MissionConflictError(
                f"Seules les missions pending peuvent être reprises (état : {mission.status.value})."
            )
        pending_steps = [step for step in mission.steps if step.status is not StepStatus.COMPLETED]
        if not pending_steps:
            raise MissionConflictError("La mission ne contient aucune étape à reprendre.")
        resume_context = mission.metadata.get("resume_context", {})
        if not isinstance(resume_context, dict):
            raise MissionConflictError("Le contexte de reprise persisté est invalide.")

        prepared: list[tuple[object, Agent, OrchestrationRequest]] = []
        for step in pending_steps:
            if step.status is not StepStatus.PENDING or not step.replay_safe:
                raise MissionConflictError(
                    f"L'étape {step.id!r} n'est pas explicitement déclarée rejouable sans risque."
                )
            if step.metadata.get("capability_id") is not None:
                raise MissionConflictError(
                    f"L'étape {step.id!r} utilise une capacité externe et exige une réconciliation."
                )
            agent_id = step.metadata.get("agent_id")
            if not isinstance(agent_id, str) or not agent_id or not self.registry.contains(agent_id):
                raise MissionConflictError(
                    f"L'agent persisté pour l'étape {step.id!r} n'est plus disponible."
                )
            agent = self.registry.get(agent_id)
            if not self.lifecycle.is_active(agent_id):
                raise MissionConflictError(
                    f"L'agent {agent_id!r} n'est pas actif ; aucune activation automatique n'est effectuée."
                )
            verification = step.metadata.get("verification_contains", [])
            if not isinstance(verification, list) or any(not isinstance(item, str) for item in verification):
                raise MissionConflictError(
                    f"Les critères de vérification de l'étape {step.id!r} sont invalides."
                )
            request = OrchestrationRequest(
                message=step.prompt,
                model=str(resume_context.get("model") or ""),
                task_id=f"resume:{mission.id}:{step.id}",
                agent_id=agent_id,
                user_id=mission.owner_id,
                project_id=mission.project_id,
                planning=False,
                max_iterations=int(resume_context.get("max_iterations", 20)),
                max_resource_attempts=int(resume_context.get("max_resource_attempts", 2)),
                timeout=resume_context.get("timeout"),
                correlation_id=str(mission.metadata.get("correlation_id") or ""),
                trace_id=str(mission.metadata.get("trace_id") or ""),
                subject_id=resume_context.get("subject_id"),
                subject_type=str(resume_context.get("subject_type") or "principal"),
                action=resume_context.get("action"),
                resource=resume_context.get("resource"),
                authorization_scope=resume_context.get("authorization_scope"),
            )
            # Re-evaluate the original authorization intent before claiming the
            # mission. A revoked permission or missing approval blocks the resume.
            self._enforce_control(request)
            prepared.append((step, agent, request))

        # A process-wide runtime id is not sufficient here: two concurrent
        # resume requests in one process must not share a lease owner.
        lease_owner = f"mission-resume-{uuid4()}"
        self.mission_manager.claim_mission(
            mission_id, lease_owner, lease_seconds=120
        )

        async def maintain_lease() -> None:
            while True:
                await asyncio.sleep(30)
                try:
                    await asyncio.to_thread(
                        self.mission_manager.heartbeat,
                        mission_id,
                        lease_owner,
                        lease_seconds=120,
                    )
                except MissionConflictError:
                    return

        heartbeat_task = asyncio.create_task(maintain_lease())
        completed_results: list[tuple[str, str]] = []
        try:
            for step in mission.steps:
                if step.status is StepStatus.COMPLETED:
                    excerpt = step.result.get("result_excerpt", "") if isinstance(step.result, dict) else ""
                    completed_results.append((step.id, str(excerpt)))
            for step, agent, step_request in prepared:
                self._raise_if_cancelled()
                self.mission_manager.start_step(
                    mission_id, step.id, lease_owner
                )
                previous = "\n\n".join(
                    f"[{step_id}]\n{output}" for step_id, output in completed_results
                )
                if previous:
                    step_request = replace(
                        step_request,
                        message=(
                            step_request.message
                            + "\n\n<jarvis_prior_step_results>\n"
                            + previous
                            + "\n</jarvis_prior_step_results>"
                        ),
                    )
                context = self.build_memory_context(step_request)
                response = await self._run_workflow_with_fallback(
                    step_request, agent, context
                )
                outputs = response.get_outputs()
                if not outputs:
                    raise RuntimeError(
                        f"La reprise de l'étape {step.id!r} n'a produit aucune sortie."
                    )
                result = str(outputs[-1])
                verification = step.metadata.get("verification_contains", [])
                report = self.verifier.verify(step.id, result, tuple(verification))
                if not report.passed:
                    self.mission_manager.fail_step(
                        mission_id,
                        step.id,
                        lease_owner,
                        "La vérification de l'étape reprise a échoué.",
                    )
                    raise RuntimeError(
                        f"La vérification de l'étape reprise {step.id!r} a échoué."
                    )
                self.mission_manager.complete_step(
                    mission_id,
                    step.id,
                    lease_owner,
                    {
                        "result_excerpt": result[:4_000],
                        "truncated": len(result) > 4_000,
                        "agent_id": agent.id,
                        "verification": "passed",
                        "resumed": True,
                    },
                )
                completed_results.append((step.id, result[:4_000]))
            return "\n\n".join(
                f"[{step_id}]\n{output}" for step_id, output in completed_results
            )
        except RunCancelled:
            await asyncio.to_thread(
                self.mission_manager.cancel_running_mission,
                mission_id,
                lease_owner,
                actor_id="local-user",
            )
            raise
        except Exception as exc:
            try:
                await asyncio.to_thread(
                    self.mission_manager.release_safe_lease,
                    mission_id,
                    lease_owner,
                    reason=f"Resume attempt stopped: {type(exc).__name__}: {str(exc)[:1_800]}",
                )
            except MissionConflictError:
                # A terminal transition or an expired lease already superseded
                # this attempt; never overwrite that newer durable decision.
                pass
            raise
        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass

    def _relax_generated_plan(
        self, plan: ExecutionPlan, task: AgentTask, request: OrchestrationRequest
    ) -> ExecutionPlan:
        """Keep a generated plan executable when it names agents that do not exist."""
        plan, relaxed = self.resource_resolver.relax_unmatched(
            plan,
            required_capabilities=tuple(task.required_capabilities),
            default_agent_id=request.agent_id,
        )
        if relaxed:
            self.logger.log(
                LogLevel.WARNING,
                "Generated plan requested unavailable agents; using the available ones",
                event="orchestration.plan_requirements_relaxed",
                correlation_id=request.correlation_id,
                task_id=request.task_id,
                metadata={"step_ids": list(relaxed)},
            )
        return plan

    async def run(self, request: OrchestrationRequest) -> str:
        """Resolve control, agent and model, inject memory context, execute through MAF, and observe the operation."""
        started = datetime.now(timezone.utc)
        trace_context = TraceContext.new(trace_id=request.trace_id)
        correlation_id = request.correlation_id or trace_context.trace_id
        self.last_resilience_report = None
        self.metric_registry.increment("jarvis.orchestrator.requests")
        self.audit_recorder.record(
            AuditEvent.new(
                AuditEventType.REQUESTED,
                "orchestrate",
                "orchestrator",
                agent_id=request.agent_id,
                task_id=request.task_id,
                correlation_id=correlation_id,
                trace_id=trace_context.trace_id,
            )
        )
        self.logger.log(
            LogLevel.INFO,
            "Orchestration request started",
            event="orchestration.started",
            correlation_id=correlation_id,
            agent_id=request.agent_id,
            task_id=request.task_id,
        )
        mission_id: str | None = None
        heartbeat_task: asyncio.Task | None = None
        try:
            self._enforce_control(request)
            decision = self.decision_engine.decide(
                request.message,
                explicit=self._planning_choice(request),
                task=request.task,
            )
            effective_request = request
            configured_agent_model = ""
            if request.agent_id is not None and self.registry.contains(request.agent_id):
                configured_agent_model = str(
                    self.registry.get(request.agent_id).configuration.get("model", "")
                ).strip()
            # An explicit model configured on a selected agent is a valid default.
            # An explicit request/model selection still takes precedence; otherwise
            # automatic capability routing is used only when the agent has no model.
            if not request.model and self.model_router is not None:
                if request.model_usage is None and configured_agent_model:
                    pass
                elif request.model_usage is None:
                    effective_request = replace(
                        request,
                        model_usage=decision.requirements.to_model_usage(),
                    )
                else:
                    merged_capabilities = tuple(dict.fromkeys(
                        (*request.model_usage.required_capabilities, *decision.requirements.capabilities)
                    ))
                    effective_usage = replace(
                        request.model_usage,
                        model_type=request.model_usage.model_type or decision.requirements.model_type,
                        required_capabilities=merged_capabilities,
                    )
                    effective_request = replace(request, model_usage=effective_usage)
            if decision.mode is DecisionMode.PLAN:
                # Registered custom agents are eligible for objective-based
                # selection during planned work. Lifecycle activation is not
                # a capability assignment and never grants tool permissions.
                for candidate in self.registry.list_agents():
                    if candidate.id.startswith("custom/"):
                        state = self.lifecycle.get_state(candidate.id)
                        if state.value in {"registered", "inactive"}:
                            self.lifecycle.activate(candidate.id)
                task = request.task or AgentTask(
                    task_id=request.task_id or f"task:{trace_context.trace_id}",
                    required_capabilities=tuple(request.selection.capabilities) if request.selection else (),
                )
                # Give the planner the actual registered capability IDs. This is
                # discovery metadata only; execution still uses the security boundary.
                available_capability_ids = []
                candidate_agents = self.registry.list_agents()
                if request.agent_id is not None:
                    candidate_agents = [
                        candidate for candidate in candidate_agents
                        if candidate.id == request.agent_id
                    ]
                for capability in self.capability_registry.list_capabilities():
                    if any(
                        self.lifecycle.is_active(candidate.id)
                        and self.security_executor.can_execute(
                            candidate.id, candidate.id, capability.id
                        )
                        for candidate in candidate_agents
                    ):
                        available_capability_ids.append(capability.id)
                task = replace(
                    task,
                    metadata={
                        **task.metadata,
                        "available_capabilities": available_capability_ids,
                        "available_agents": [
                            {
                                "role": candidate.role,
                                "capabilities": list(candidate.capabilities),
                            }
                            for candidate in candidate_agents
                            if self.lifecycle.is_active(candidate.id)
                        ],
                    },
                )
                declared_steps = bool(task.metadata.get("steps"))
                plan = self.planner.plan(request.message, task=task)
                if not declared_steps:
                    plan = self._relax_generated_plan(plan, task, request)
                if request.agent_id is None:
                    # For capability steps without an explicit agent, choose only
                    # an active agent already assigned and authorized for that capability.
                    # This selects an existing permission; it never grants one.
                    resolved_plan_steps = []
                    for planned_step in plan.steps:
                        if planned_step.capability_id is not None and planned_step.agent_id is None:
                            criteria = AgentSelectionCriteria(
                                role=planned_step.role,
                                capabilities=planned_step.required_capabilities,
                                pole_id=planned_step.pole_id,
                                team_id=planned_step.team_id,
                            )
                            candidates = self.assignment.select(criteria)
                            authorized = [
                                candidate
                                for candidate in candidates
                                if self.lifecycle.is_active(candidate.id)
                                and self.security_executor.can_execute(
                                    candidate.id, candidate.id, planned_step.capability_id
                                )
                            ]
                            if not authorized:
                                raise LookupError(
                                    f"Aucun agent actif et autorisé ne peut exécuter "
                                    f"la capacité '{planned_step.capability_id}'."
                                )
                            planned_step = replace(planned_step, agent_id=authorized[0].id)
                        resolved_plan_steps.append(planned_step)
                    if tuple(resolved_plan_steps) != plan.steps:
                        plan = ExecutionPlan(
                            plan.goal,
                            plan.analysis,
                            tuple(resolved_plan_steps),
                            plan.strategy,
                            plan.metadata,
                        )
                completed: list[tuple[str, str]] = []
                revisions = 0
                agent = None
                parallel_enabled = task.metadata.get("parallel") is True
                max_parallel_steps = task.metadata.get("max_parallel_steps", 3)
                if parallel_enabled and (
                    isinstance(max_parallel_steps, bool)
                    or not isinstance(max_parallel_steps, int)
                    or not 2 <= max_parallel_steps <= 4
                ):
                    raise ValueError(
                        "max_parallel_steps doit être un entier compris entre 2 et 4."
                    )

                resolved_steps = {
                    item.id: item
                    for item in self.resource_resolver.resolve(
                        plan, default_agent_id=request.agent_id
                    )
                }
                team_plan = self.team_generator.generate(plan, resolved_steps)
                team_assignments = {
                    item.step_id: item for item in team_plan.assignments
                }

                if self.mission_manager is not None:
                    # Only pure model steps are eligible for explicit recovery.
                    # Capability steps can have external effects and their payloads
                    # are deliberately not persisted for automatic replay.
                    resumable_request = (
                        request.autonomy_policy is None
                        and request.autonomy_evidence is None
                        and request.autonomy_context is None
                        and request.model_usage is None
                        and request.model_controls is None
                    )
                    mission_steps = tuple(
                        MissionStepSpec(
                            id=step.id,
                            objective=step.objective[:4_000],
                            prompt=step.prompt[:16_000],
                            depends_on=step.depends_on,
                            replay_safe=(
                                resumable_request
                                and resolved_steps[step.id].capability_id is None
                            ),
                            metadata={
                                "agent_id": resolved_steps[step.id].agent_id,
                                "role": team_assignments[step.id].role,
                                "required_capabilities": list(team_assignments[step.id].required_capabilities),
                                "preferred_capabilities": list(team_assignments[step.id].preferred_capabilities),
                                "capability_id": resolved_steps[step.id].capability_id,
                                "verification_contains": list(step.verification_contains),
                            },
                        )
                        for step in plan.execution_order()
                    )
                    mission = self.mission_manager.create_mission(
                        request.message[:4_000],
                        mission_steps,
                        owner_id=(request.user_id or "local-user"),
                        project_id=request.project_id,
                        metadata={
                            "task_id": request.task_id,
                            "correlation_id": correlation_id,
                            "trace_id": trace_context.trace_id,
                            "agent_team": team_plan.to_metadata(),
                            "resume_context": {
                                "model": request.model,
                                "subject_id": request.subject_id,
                                "subject_type": request.subject_type,
                                "action": request.action,
                                "resource": request.resource,
                                "authorization_scope": request.authorization_scope,
                                "max_iterations": request.max_iterations,
                                "max_resource_attempts": request.max_resource_attempts,
                                "timeout": request.timeout,
                            },
                        },
                    )
                    mission_id = mission.id
                    run = current_run()
                    if run is not None:
                        run.mission_id = mission_id
                    self.mission_manager.claim_mission(
                        mission_id, self.runtime_instance_id, lease_seconds=120
                    )

                    async def maintain_mission_lease() -> None:
                        while True:
                            await asyncio.sleep(30)
                            try:
                                await asyncio.to_thread(
                                    self.mission_manager.heartbeat,
                                    mission_id,
                                    self.runtime_instance_id,
                                    lease_seconds=120,
                                )
                            except MissionConflictError:
                                return

                    heartbeat_task = asyncio.create_task(maintain_mission_lease())

                async def execute_plan_step(step, prior_results):
                    resolved_step = resolved_steps.get(step.id)
                    if resolved_step is None:
                        raise RuntimeError(f"No resolved resource for step '{step.id}'.")
                    if not resolved_step.agent_id:
                        raise RuntimeError(f"No agent resolved for step '{step.id}'.")
                    step_agent = self.registry.get(resolved_step.agent_id)
                    if not self.lifecycle.is_active(step_agent.id):
                        raise ValueError(f"L'agent '{step_agent.id}' n'est pas actif.")

                    if resolved_step.capability_id is not None:
                        if resolved_step.action != "execute":
                            raise ValueError(
                                f"L'action '{resolved_step.action}' n'est pas prise en charge "
                                "pour une étape de capacité."
                            )
                        # The capability's registered permission resource/action is
                        # authoritative; planner-supplied resource text grants no access.
                        capability_value = self.execute_capability(
                            subject_id=step_agent.id,
                            agent_id=step_agent.id,
                            capability_id=resolved_step.capability_id,
                            payload=resolved_step.capability_payload,
                        )
                        step_result = str(capability_value)
                        report = self.verifier.verify(
                            step.id, step_result, step.verification_contains
                        )
                        return step_agent, step.id, step_result, report

                    step_request = OrchestrationRequest(
                        message=step.prompt,
                        model=effective_request.model,
                        session_id=request.session_id,
                        task_id=(f"{request.task_id}:{step.id}" if request.task_id else f"task:{step.id}"),
                        max_iterations=request.max_iterations,
                        max_resource_attempts=request.max_resource_attempts,
                        timeout=request.timeout,
                        agent_id=step_agent.id,
                        selection=request.selection,
                        task=request.task,
                        memory_limit=request.memory_limit,
                        model_usage=effective_request.model_usage,
                        model_controls=effective_request.model_controls,
                        subject_id=request.subject_id,
                        action=request.action,
                        resource=request.resource,
                        authorization_scope=request.authorization_scope,
                        autonomy_policy=request.autonomy_policy,
                        autonomy_evidence=request.autonomy_evidence,
                        autonomy_context=request.autonomy_context,
                        autonomy_configured_max=request.autonomy_configured_max,
                        autonomy_thresholds=request.autonomy_thresholds,
                        correlation_id=request.correlation_id,
                        trace_id=request.trace_id,
                        user_id=request.user_id,
                        project_id=request.project_id,
                        personality_profile=request.personality_profile,
                    )
                    if prior_results:
                        previous = "\n\n".join(
                            f"[{step_id}]\n{output}" for step_id, output in prior_results
                        )
                        step_request = replace(
                            step_request,
                            message=(
                                step_request.message
                                + "\n\n<jarvis_prior_step_results>\n"
                                + previous
                                + "\n</jarvis_prior_step_results>"
                            ),
                        )
                    context = self.build_memory_context(step_request)
                    response = await self._run_workflow_with_fallback(
                        step_request,
                        step_agent,
                        context,
                    )
                    outputs = response.get_outputs()
                    if not outputs:
                        raise RuntimeError(
                            f"Le workflow M.A.F. n'a produit aucune sortie pour {step.id}."
                        )
                    step_result = str(outputs[-1])
                    report = self.verifier.verify(
                        step.id, step_result, step.verification_contains
                    )
                    return step_agent, step.id, step_result, report

                while True:
                    self._raise_if_cancelled()
                    completed_ids = {step_id for step_id, _ in completed}
                    remaining = [
                        step for step in plan.execution_order()
                        if step.id not in completed_ids
                    ]
                    if not remaining:
                        break
                    ready = [
                        step for step in remaining
                        if set(step.depends_on) <= completed_ids
                    ]
                    if not ready:
                        raise RuntimeError("Aucune étape prête : le plan contient des dépendances non résolues.")
                    wave = ready[:max_parallel_steps] if parallel_enabled else ready[:1]
                    if mission_id is not None:
                        for step in wave:
                            self.mission_manager.start_step(
                                mission_id, step.id, self.runtime_instance_id
                            )
                    prior_results = tuple(completed)
                    wave_results = await asyncio.gather(
                        *(execute_plan_step(step, prior_results) for step in wave),
                        return_exceptions=True,
                    )
                    failures = [item for item in wave_results if isinstance(item, BaseException)]
                    if failures:
                        self._raise_if_cancelled()
                        if mission_id is not None:
                            self.mission_manager.fail_mission(
                                mission_id,
                                actor_id=self.runtime_instance_id,
                                reason=str(failures[0])[:2_000],
                            )
                            mission_id = None
                        raise failures[0]

                    verification_failures = []
                    for item in wave_results:
                        step_agent, step_id, step_result, report = item
                        agent = step_agent
                        if report.passed:
                            completed.append((step_id, step_result))
                            if mission_id is not None:
                                self.mission_manager.complete_step(
                                    mission_id,
                                    step_id,
                                    self.runtime_instance_id,
                                    {
                                        "result_excerpt": step_result[:4_000],
                                        "truncated": len(step_result) > 4_000,
                                        "agent_id": step_agent.id,
                                        "verification": "passed",
                                    },
                                )
                        else:
                            verification_failures.append((step_id, report))
                            if mission_id is not None:
                                self.mission_manager.mark_step_needs_revision(
                                    mission_id,
                                    step_id,
                                    self.runtime_instance_id,
                                    "Plan-step verification did not pass.",
                                )

                    if verification_failures:
                        if len(verification_failures) > 1:
                            failed_ids = ", ".join(step_id for step_id, _ in verification_failures)
                            raise RuntimeError(
                                "La vérification de plusieurs étapes parallèles a échoué "
                                f"({failed_ids}) ; aucune révision automatique ambiguë n'est tentée."
                            )
                        failed_step_id, report = verification_failures[0]
                        if revisions >= request.max_plan_revisions:
                            raise RuntimeError(
                                f"La vérification de l'étape '{failed_step_id}' a échoué "
                                f"après {revisions} révision(s)."
                            )
                        revisions += 1
                        plan = self.planner.revise(
                            plan,
                            failed_step=failed_step_id,
                            failure="; ".join(
                                check.name for check in report.checks
                                if check.status.value == "failed"
                            ) or "verification failed",
                            completed_results=tuple(completed),
                        )
                        if not declared_steps:
                            plan = self._relax_generated_plan(plan, task, request)
                        resolved_steps = {
                            item.id: item
                            for item in self.resource_resolver.resolve(
                                plan, default_agent_id=request.agent_id
                            )
                        }
                        team_plan = self.team_generator.generate(plan, resolved_steps)
                        team_assignments = {
                            item.step_id: item for item in team_plan.assignments
                        }
                        if mission_id is not None:
                            revised_steps = tuple(
                                MissionStepSpec(
                                    id=step.id,
                                    objective=step.objective[:4_000],
                                    prompt=step.prompt[:16_000],
                                    depends_on=step.depends_on,
                                    replay_safe=False,
                                    metadata={
                                        "agent_id": team_assignments[step.id].agent_id,
                                        "role": team_assignments[step.id].role,
                                        "required_capabilities": list(team_assignments[step.id].required_capabilities),
                                        "preferred_capabilities": list(team_assignments[step.id].preferred_capabilities),
                                        "capability_id": team_assignments[step.id].capability_id,
                                    },
                                )
                                for step in plan.execution_order()
                            )
                            self.mission_manager.replace_pending_steps(
                                mission_id, self.runtime_instance_id, revised_steps
                            )
                            current_mission = self.mission_manager.get_mission(mission_id)
                            self.mission_manager.update_metadata(
                                mission_id,
                                self.runtime_instance_id,
                                {
                                    **current_mission.metadata,
                                    "agent_team": team_plan.to_metadata(),
                                },
                            )
                if agent is None:
                    raise RuntimeError("Le plan ne contient aucune étape exécutable.")
                if len(plan.steps) == 1 and plan.steps[0].prompt == plan.goal and plan.steps[0].capability_id is None:
                    # No real plan was produced: the internal "[step-1]" label is noise.
                    result = completed[0][1]
                else:
                    result = "\n\n".join(f"[{step_id}]\n{output}" for step_id, output in completed)
            else:
                agent = self.resolve_agent(effective_request)
                context = self.build_memory_context(effective_request)
                run = current_run()
                if run is not None:
                    run.answering = True
                response = await self._run_workflow_with_fallback(
                    effective_request,
                    agent,
                    context,
                )
                outputs = response.get_outputs()
                if not outputs:
                    raise RuntimeError("Le workflow M.A.F. n'a produit aucune sortie.")
                result = str(outputs[-1])
            self.metric_registry.increment("jarvis.orchestrator.successes")
            self.audit_recorder.record(
                AuditEvent.new(
                    AuditEventType.COMPLETED,
                    "orchestrate",
                    "orchestrator",
                    agent_id=agent.id,
                    task_id=request.task_id,
                    correlation_id=correlation_id,
                    trace_id=trace_context.trace_id,
                    outcome="success",
                )
            )
            self.logger.log(
                LogLevel.INFO,
                "Orchestration request completed",
                event="orchestration.completed",
                correlation_id=correlation_id,
                agent_id=agent.id,
                task_id=request.task_id,
            )
            return result
        except Exception as exc:
            if mission_id is not None and self.mission_manager is not None:
                try:
                    current_mission = self.mission_manager.get_mission(mission_id)
                    if current_mission.status.value == "running" and isinstance(exc, RunCancelled):
                        self.mission_manager.cancel_running_mission(
                            mission_id, self.runtime_instance_id, actor_id="local-user"
                        )
                    elif current_mission.status.value == "running":
                        self.mission_manager.fail_mission(
                            mission_id,
                            actor_id=self.runtime_instance_id,
                            reason=str(exc)[:2_000],
                        )
                except Exception:
                    # Preserve the original orchestration error. The mission
                    # manager's lease recovery will quarantine uncertain steps.
                    pass
            if not isinstance(exc, RunCancelled):
                # Classify at the actual execution boundary. The controller only
                # recommends handling; it never replays potentially side-effecting work.
                try:
                    self.last_resilience_report = self.resilience.classify_failure(
                        exc,
                        correlation_id=correlation_id,
                        source="orchestrator",
                        component="maf-workflow",
                        context={
                            "task_id": request.task_id or "",
                            "agent_id": request.agent_id or "",
                        },
                    )
                except Exception:
                    # Diagnostics must never replace the original execution error.
                    self.last_resilience_report = None
            self.metric_registry.increment("jarvis.orchestrator.failures")
            resilience_metadata = {}
            if self.last_resilience_report is not None:
                resilience_metadata = {
                    "handling_action": self.last_resilience_report.handling.action.value,
                    "recovery_action": self.last_resilience_report.recovery.action.value,
                    "degradation_level": self.last_resilience_report.degradation.level.value,
                    "resilience_error_id": self.last_resilience_report.error.id,
                }
            self.audit_recorder.record(
                AuditEvent.new(
                    AuditEventType.FAILED,
                    "orchestrate",
                    "orchestrator",
                    agent_id=request.agent_id,
                    task_id=request.task_id,
                    correlation_id=correlation_id,
                    trace_id=trace_context.trace_id,
                    outcome="cancelled" if isinstance(exc, RunCancelled) else "failure",
                    reason=redact_text(str(exc)),
                    metadata=resilience_metadata,
                )
            )
            self.logger.log(
                LogLevel.INFO if isinstance(exc, RunCancelled) else LogLevel.ERROR,
                "Orchestration request stopped" if isinstance(exc, RunCancelled) else "Orchestration request failed",
                event="orchestration.failed",
                correlation_id=correlation_id,
                agent_id=request.agent_id,
                task_id=request.task_id,
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            raise
        finally:
            if heartbeat_task is not None:
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass
            ended = datetime.now(timezone.utc)
            duration = (ended - started).total_seconds()
            self.metric_registry.observe(
                "jarvis.orchestrator.duration_seconds",
                duration,
            )
            failed = any(
                event.trace_id == trace_context.trace_id and event.event_type is AuditEventType.FAILED
                for event in self.audit_recorder.events(trace_id=trace_context.trace_id)
            )
            status = TraceStatus.ERROR if failed else TraceStatus.OK
            self.trace_recorder.record(
                TraceSpan(
                    context=trace_context,
                    operation="orchestrate",
                    component="orchestrator",
                    started_at=started,
                    ended_at=ended,
                    status=status,
                    attributes={"correlation_id": correlation_id},
                )
            )


__all__ = [
    "HermesExecutor",
    "JarvisOrchestrator",
    "OrchestrationRequest",
    "ResolvedAgentRequest",
]
