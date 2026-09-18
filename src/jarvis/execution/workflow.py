"""Controlled, observable execution of registered JARVIS capabilities.

This layer deliberately does not execute arbitrary Python, shell commands, or
network operations. It composes already-registered capabilities and keeps the
existing permission/security boundary authoritative.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from jarvis.orchestrator import JarvisOrchestrator


@dataclass(frozen=True, slots=True)
class ExecutionPolicy:
    """Execution guardrails applied before a workflow starts."""

    allow_risk_levels: frozenset[str] = frozenset({"low"})
    require_human_approval_for: frozenset[str] = frozenset({"medium", "high", "critical"})
    stop_on_error: bool = True

    def permits(self, risk_level: str, *, human_approved: bool) -> bool:
        if risk_level not in self.allow_risk_levels:
            return False
        if risk_level in self.require_human_approval_for and not human_approved:
            return False
        return True


@dataclass(frozen=True, slots=True)
class ExecutionStep:
    """One capability invocation in a workflow."""

    id: str
    capability_id: str
    payload: Any = None
    human_approved: bool = False


@dataclass(frozen=True, slots=True)
class WorkflowDefinition:
    """Ordered, declarative workflow made only of registered capabilities."""

    id: str
    steps: tuple[ExecutionStep, ...] = ()

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("workflow id must be non-empty")
        ids = [step.id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("workflow step ids must be unique")


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """Result of one workflow execution."""

    workflow_id: str
    success: bool
    outputs: Mapping[str, Any] = field(default_factory=dict)
    failed_step_id: str | None = None
    error: str | None = None


class WorkflowExecutor:
    """Execute workflows through JARVIS's existing capability/security boundary."""

    def __init__(self, orchestrator: JarvisOrchestrator, *, policy: ExecutionPolicy | None = None) -> None:
        self.orchestrator = orchestrator
        self.policy = policy or ExecutionPolicy()

    def execute(self, workflow: WorkflowDefinition, *, subject_id: str, agent_id: str) -> ExecutionResult:
        outputs: dict[str, Any] = {}
        for step in workflow.steps:
            try:
                capability = self.orchestrator.capability_registry.get(step.capability_id)
                if not self.policy.permits(capability.risk_level, human_approved=step.human_approved):
                    raise PermissionError(
                        f"Workflow policy denied step '{step.id}' (risk={capability.risk_level})."
                    )
                payload = self._resolve_payload(step.payload, outputs)
                outputs[step.id] = self.orchestrator.execute_capability(
                    subject_id=subject_id,
                    agent_id=agent_id,
                    capability_id=step.capability_id,
                    payload=payload,
                )
            except Exception as exc:
                if self.policy.stop_on_error:
                    return ExecutionResult(
                        workflow_id=workflow.id, success=False, outputs=outputs,
                        failed_step_id=step.id, error=str(exc),
                    )
                outputs[step.id] = {"error": str(exc)}
        return ExecutionResult(workflow_id=workflow.id, success=True, outputs=outputs)

    @staticmethod
    def _resolve_payload(payload: Any, outputs: Mapping[str, Any]) -> Any:
        """Resolve simple step references without evaluating code."""
        if isinstance(payload, str) and payload.startswith("$" + "{") and payload.endswith("}"):
            return outputs.get(payload[2:-1])
        if isinstance(payload, dict):
            return {key: WorkflowExecutor._resolve_payload(value, outputs) for key, value in payload.items()}
        if isinstance(payload, list):
            return [WorkflowExecutor._resolve_payload(value, outputs) for value in payload]
        return payload
