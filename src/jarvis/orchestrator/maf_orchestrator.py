"""Microsoft Agent Framework orchestration layer for JARVIS Enterprise."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler

from jarvis.agents import AgentCoordinator, AgentTask
from jarvis.communication import (
    ChannelKind,
    CommunicationMessage,
    CommunicationRouter,
    MessageKind,
)
from jarvis.core import (
    Agent,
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
    CapabilityExecutor,
    CapabilityRegistry,
    ControlDecision,
    ControlEvaluator,
    ControlOutcome,
    Organization,
    OrganizationManager,
    PermissionAssignmentRegistry,
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
    SecurityController,
    SecurityControlledExecutor,
    Tool,
    ToolRegistry,
)
from jarvis.intelligence import (
    ModelControlConstraints,
    ModelRegistry,
    ModelRouter,
    load_model_registry,
    ModelUsageRequest,
)
from jarvis.interfaces import AgentRuntime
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
)
from jarvis.runtime import HermesAdapter
from .decision import DecisionEngine, DecisionMode
from .fallback import ResourceFallback
from .planning import ExecutionPlan, ResourceResolver, RuntimePlanner
from .verification import OrchestrationVerifier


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


@dataclass(frozen=True)
class ResolvedAgentRequest:
    """Execution request after organizational and model resolution."""

    request: OrchestrationRequest
    agent: Agent
    context: str = ""
    resolved_model: str = ""


class HermesExecutor(Executor):
    """MAF executor that delegates execution to a JARVIS runtime interface."""

    def __init__(self, runtime: AgentRuntime | None = None, *, id: str = "hermes") -> None:
        super().__init__(id=id)
        self.runtime = runtime or HermesAdapter()

    @handler
    async def execute_request(
        self,
        request: ResolvedAgentRequest,
        ctx: WorkflowContext[str],
    ) -> None:
        message = PersonalityManager(request.request.personality_profile or PersonalityProfile()).compose_message(
            request.request.message,
            session_id=request.request.session_id,
            user_id=request.request.user_id,
            project_id=request.request.project_id,
        )
        if request.context:
            message = (
                "<jarvis_memory_context>\n"
                f"{request.context}\n"
                "</jarvis_memory_context>\n\n"
                f"{message}"
            )

        response = await asyncio.to_thread(
            self.runtime.chat,
            message,
            model=request.resolved_model,
            session_id=request.request.session_id,
            task_id=request.request.task_id,
            max_iterations=request.request.max_iterations,
            timeout=request.request.timeout,
        )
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
        tool_registry: ToolRegistry | None = None,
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
        planner=None,
        verifier=None,
    ) -> None:
        self.registry = registry or AgentRegistry()
        self.organization = OrganizationManager(
            organization or Organization(id="jarvis", name="JARVIS Enterprise")
        )
        self.lifecycle = lifecycle or AgentLifecycleManager(self.registry)
        self.assignment = assignment or AgentAssignmentManager(self.registry, self.organization)
        self.coordinator = AgentCoordinator(self.assignment, self.lifecycle)

        self.capability_registry = capability_registry or CapabilityRegistry()
        self.tool_registry = tool_registry or ToolRegistry()
        self._resource_catalog = ResourceCatalog()
        self.capability_assignment = capability_assignment or CapabilityAssignmentManager(
            self.registry, self.capability_registry
        )
        self.capability_executor = capability_executor or CapabilityExecutor(
            self.registry, self.capability_registry, self.capability_assignment
        )
        self.security_controller = security_controller or SecurityController()
        self.security_executor = SecurityControlledExecutor(
            self.capability_executor, self.security_controller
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
        self.authorization_evaluator = authorization_evaluator or (
            AuthorizationEvaluator(permission_registry)
            if permission_registry is not None
            else None
        )
        if self.authorization_evaluator is not None and self.permission_registry is None:
            raise ValueError("Un évaluateur d'autorisation nécessite un registre de permissions.")
        self.control_evaluator = control_evaluator or ControlEvaluator()

        self.logger = logger or StructuredLogger("orchestrator")
        self.metric_registry = metric_registry or MetricRegistry()
        self.trace_recorder = trace_recorder or TraceRecorder()
        self.audit_recorder = audit_recorder or AuditRecorder()
        self.health_registry = health_registry or HealthRegistry()
        self._register_observability_metrics()
        self._register_health_checks()

        self.hermes_executor = HermesExecutor(runtime)
        self.planner = planner or RuntimePlanner(self.hermes_executor.runtime)
        self.decision_engine = DecisionEngine()
        self.resource_resolver = ResourceResolver(self.coordinator)
        self.verifier = verifier or OrchestrationVerifier()
        self.workflow = WorkflowBuilder(start_executor=self.hermes_executor).build()
        self.refresh_resource_catalog()

    @property
    def resource_catalog(self) -> ResourceCatalog:
        """Return a freshly synchronized, provider-neutral resource catalog."""
        return self.refresh_resource_catalog()

    def refresh_resource_catalog(self) -> ResourceCatalog:
        """Rebuild the catalog from specialized registries without copying secrets."""
        resources: list[ResourceDescriptor] = []
        if self.model_registry is not None:
            for model in self.model_registry.list():
                resources.append(ResourceDescriptor(
                    id=f"model:{model.id}",
                    kind=ResourceKind.MODEL,
                    name=model.name,
                    description=model.description,
                    capabilities=tuple(capability.value for capability in model.capabilities),
                    metadata={
                        "provider": model.provider,
                        "model_type": model.model_type.value,
                        "model_id": model.model_id,
                    },
                    enabled=True,
                ))
        for agent in self.registry.list_agents():
            try:
                lifecycle_state = self.lifecycle.get_state(agent.id).value
            except KeyError:
                lifecycle_state = "unmanaged"
            resources.append(ResourceDescriptor(
                id=f"agent:{agent.id}",
                kind=ResourceKind.AGENT,
                name=agent.name,
                description=agent.description,
                capabilities=tuple(agent.capabilities),
                metadata={"role": agent.role, "lifecycle_state": lifecycle_state},
                enabled=lifecycle_state == "active",
            ))
        for capability in self.capability_registry.list_capabilities():
            resources.append(ResourceDescriptor(
                id=f"capability:{capability.id}",
                kind=ResourceKind.CAPABILITY,
                name=capability.name,
                description=capability.description,
                capabilities=(capability.id,),
                constraints={
                    "risk_level": capability.risk_level,
                    "permission_action": capability.permission_action,
                    "permission_resource": capability.permission_resource,
                },
                enabled=True,
            ))
        for tool in self.tool_registry.list_tools():
            resources.append(ResourceDescriptor(
                id=f"tool:{tool.id}",
                kind=ResourceKind.TOOL,
                name=tool.name,
                description=tool.description,
                capabilities=tool.capabilities,
                enabled=tool.enabled,
            ))
        self._resource_catalog = ResourceCatalog(sorted(resources, key=lambda resource: resource.id))
        return self._resource_catalog

    def list_resources(
        self,
        *,
        kind: ResourceKind | None = None,
        enabled_only: bool = False,
    ) -> list[ResourceDescriptor]:
        """List a fresh resource snapshot, optionally filtered by kind or state."""
        return self.resource_catalog.list(kind=kind, enabled_only=enabled_only)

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
        self.refresh_resource_catalog()

    def register_capability(self, capability: Capability) -> None:
        """Register capability metadata and refresh resource discovery."""
        self.capability_registry.register(capability)
        self.refresh_resource_catalog()

    def register_tool(self, tool: Tool) -> None:
        """Register a tool declaration and refresh resource discovery."""
        self.tool_registry.register(tool)
        self.refresh_resource_catalog()

    def resolve_agent(self, request: OrchestrationRequest) -> Agent:
        """Resolve exactly one active agent for an orchestration request."""
        if request.agent_id is not None:
            agent = self.registry.get(request.agent_id)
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

    def resolve_model(
        self,
        request: OrchestrationRequest,
        agent: Agent,
        *,
        excluded_model_ids: tuple[str, ...] = (),
    ) -> str:
        """Resolve the provider model identifier through the existing routing contract."""
        configured_model = str(agent.configuration.get("model", ""))
        if request.model_usage is None:
            return request.model or configured_model
        if self.model_router is None:
            raise ValueError("Le routage de modèle nécessite un ModelRegistry configuré.")

        selection = request.model_usage.to_selection_request(
            excluded_model_ids=excluded_model_ids,
        )
        result = self.model_router.select(selection, request.model_controls)
        return result.model.model_id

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
            resolved_model = self.resolve_model(
                request,
                agent,
                excluded_model_ids=excluded,
            )
            try:
                return await self.workflow.run(
                    ResolvedAgentRequest(
                        request=request,
                        agent=agent,
                        context=context,
                        resolved_model=resolved_model,
                    )
                )
            except Exception as exc:
                if request.model_usage is None or request.model_usage.model_id is not None:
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
                try:
                    self.resolve_model(request, agent, excluded_model_ids=excluded)
                except LookupError as selection_error:
                    raise RuntimeError(
                        "Toutes les ressources compatibles ont échoué ou ont été épuisées."
                    ) from selection_error

    def evaluate_control(
        self,
        *,
        subject_id: str,
        action: str,
        resource: str,
        scope: str,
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
            autonomy_policy=request.autonomy_policy,
            autonomy_evidence=request.autonomy_evidence,
            autonomy_context=request.autonomy_context,
            autonomy_configured_max=request.autonomy_configured_max,
            autonomy_thresholds=request.autonomy_thresholds,
        )
        if decision.outcome is ControlOutcome.DENIED:
            raise PermissionError(decision.authorization.reason)
        if decision.requires_human_control:
            raise PermissionError(
                "L'exécution orchestrée nécessite une validation ou une supervision humaine."
            )
        return decision

    def register_capability_handler(self, capability_id: str, handler) -> None:
        """Register one concrete implementation at the capability boundary."""
        self.capability_executor.register_handler(capability_id, handler)

    def execute_capability(
        self,
        subject_id: str,
        agent_id: str,
        capability_id: str,
        payload=None,
    ):
        """Authorize and execute an assigned capability through the orchestration boundary."""
        agent = self.registry.get(agent_id)
        if not self.lifecycle.is_active(agent.id):
            raise ValueError(f"L'agent '{agent.id}' n'est pas actif.")
        return self.security_executor.execute(subject_id, agent_id, capability_id, payload)

    def can_execute_capability(
        self,
        subject_id: str,
        agent_id: str,
        capability_id: str,
    ) -> bool:
        """Check security, lifecycle, assignment and implementation readiness."""
        agent = self.registry.get(agent_id)
        if not self.lifecycle.is_active(agent.id):
            return False
        return self.security_executor.can_execute(subject_id, agent_id, capability_id)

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

    async def run(self, request: OrchestrationRequest) -> str:
        """Resolve control, agent and model, inject memory context, execute through MAF, and observe the operation."""
        started = datetime.now(timezone.utc)
        trace_context = TraceContext.new(trace_id=request.trace_id)
        correlation_id = request.correlation_id or trace_context.trace_id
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
        try:
            self._enforce_control(request)
            decision = self.decision_engine.decide(
                request.message,
                explicit=request.planning,
                task=request.task,
            )
            effective_request = request
            if not request.model and self.model_router is not None:
                if request.model_usage is None:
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
                task = request.task or AgentTask(
                    task_id=request.task_id or f"task:{trace_context.trace_id}",
                    required_capabilities=tuple(request.selection.capabilities) if request.selection else (),
                )
                plan = self.planner.plan(request.message, task=task)
                completed: list[tuple[str, str]] = []
                revisions = 0
                pending = list(plan.execution_order())
                agent = None
                while pending:
                    step = pending.pop(0)
                    resolved_step = self.resource_resolver.resolve(
                        ExecutionPlan(plan.goal, plan.analysis, (step,), plan.strategy, plan.metadata),
                        default_agent_id=request.agent_id,
                    )[0]
                    if not resolved_step.agent_id:
                        raise RuntimeError(f"No agent resolved for step '{step.id}'.")
                    agent = self.registry.get(resolved_step.agent_id)
                    if not self.lifecycle.is_active(agent.id):
                        raise ValueError(f"L'agent '{agent.id}' n'est pas actif.")

                    step_request = OrchestrationRequest(
                        message=step.prompt,
                        model=effective_request.model,
                        session_id=request.session_id,
                        task_id=(f"{request.task_id}:{step.id}" if request.task_id else f"task:{step.id}"),
                        max_iterations=request.max_iterations,
                        max_resource_attempts=request.max_resource_attempts,
                        timeout=request.timeout,
                        agent_id=agent.id,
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
                    if completed:
                        previous = "\n\n".join(f"[{step_id}]\n{output}" for step_id, output in completed)
                        step_request = OrchestrationRequest(
                            **{**step_request.__dict__, "message": step_request.message + "\n\n<jarvis_prior_step_results>\n" + previous + "\n</jarvis_prior_step_results>"}
                        )
                    context = self.build_memory_context(step_request)
                    response = await self._run_workflow_with_fallback(
                        step_request,
                        agent,
                        context,
                    )
                    outputs = response.get_outputs()
                    if not outputs:
                        raise RuntimeError(f"Le workflow M.A.F. n'a produit aucune sortie pour {step.id}.")
                    step_result = str(outputs[-1])
                    report = self.verifier.verify(step.id, step_result, step.verification_contains)
                    if not report.passed:
                        if revisions >= request.max_plan_revisions:
                            raise RuntimeError(f"La vérification de l'étape '{step.id}' a échoué après {revisions} révision(s).")
                        revisions += 1
                        plan = self.planner.revise(
                            plan,
                            failed_step=step.id,
                            failure="; ".join(check.name for check in report.checks if check.status.value == "failed") or "verification failed",
                            completed_results=tuple(completed),
                        )
                        pending = list(plan.execution_order())
                        completed_ids = {step_id for step_id, _ in completed}
                        pending = [item for item in pending if item.id not in completed_ids]
                        continue
                    completed.append((step.id, step_result))
                if agent is None:
                    raise RuntimeError("Le plan ne contient aucune étape exécutable.")
                result = "\n\n".join(f"[{step_id}]\n{output}" for step_id, output in completed)
            else:
                agent = self.resolve_agent(effective_request)
                context = self.build_memory_context(effective_request)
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
            self.metric_registry.increment("jarvis.orchestrator.failures")
            self.audit_recorder.record(
                AuditEvent.new(
                    AuditEventType.FAILED,
                    "orchestrate",
                    "orchestrator",
                    agent_id=request.agent_id,
                    task_id=request.task_id,
                    correlation_id=correlation_id,
                    trace_id=trace_context.trace_id,
                    outcome="failure",
                    reason=str(exc),
                )
            )
            self.logger.log(
                LogLevel.ERROR,
                "Orchestration request failed",
                event="orchestration.failed",
                correlation_id=correlation_id,
                agent_id=request.agent_id,
                task_id=request.task_id,
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            raise
        finally:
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
