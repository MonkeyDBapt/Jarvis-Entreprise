"""Goal analysis, planning and resource-resolution contracts for JARVIS."""
from __future__ import annotations
import json, re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from jarvis.agents import AgentCoordinator, AgentTask

@dataclass(frozen=True, slots=True)
class PlanStep:
    id: str
    objective: str
    prompt: str
    required_capabilities: tuple[str, ...] = ()
    preferred_capabilities: tuple[str, ...] = ()
    agent_id: str | None = None
    capability_id: str | None = None
    action: str = "execute"
    resource: str = "orchestration"
    verification_contains: tuple[str, ...] = ()
    role: str | None = None
    pole_id: str | None = None
    team_id: str | None = None
    depends_on: tuple[str, ...] = ()
    capability_payload: object = None

    def __post_init__(self) -> None:
        if self.capability_id is not None and (
            not isinstance(self.capability_id, str) or not self.capability_id.strip()
        ):
            raise ValueError("capability_id must be a non-empty string or None")
        if self.capability_payload is not None:
            if self.capability_id is None:
                raise ValueError("capability_payload requires capability_id")
            try:
                serialized = json.dumps(self.capability_payload, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError, RecursionError) as exc:
                raise ValueError("capability_payload must be valid JSON data") from exc
            if len(serialized.encode("utf-8")) > 65_536:
                raise ValueError("capability_payload exceeds 65536 bytes")

@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    goal: str
    analysis: str
    steps: tuple[PlanStep, ...]
    strategy: str = "single-pass"
    metadata: dict[str, object] = field(default_factory=dict)
    def __post_init__(self) -> None:
        if not self.goal.strip() or not self.steps: raise ValueError("plan requires a non-empty goal and at least one step")
        if len({step.id for step in self.steps}) != len(self.steps): raise ValueError("plan step ids must be unique")
        ids = {step.id for step in self.steps}
        for step in self.steps:
            missing = set(step.depends_on) - ids
            if missing: raise ValueError("plan contains unknown dependencies")
        self.execution_order()
    def execution_order(self) -> tuple[PlanStep, ...]:
        remaining = {step.id: step for step in self.steps}
        completed: set[str] = set()
        ordered: list[PlanStep] = []
        while remaining:
            ready = [step for step in self.steps if step.id in remaining and set(step.depends_on) <= completed]
            if not ready: raise ValueError("plan dependencies contain a cycle")
            for step in ready:
                ordered.append(step)
                completed.add(step.id)
                remaining.pop(step.id)
        return tuple(ordered)

class Planner(Protocol):
    def plan(self, goal: str, *, task: AgentTask | None = None) -> ExecutionPlan: ...
    def revise(self, plan: ExecutionPlan, *, failed_step: str, failure: str, completed_results: tuple[tuple[str, str], ...] = ()) -> ExecutionPlan: ...

class RuleBasedPlanner:
    def plan(self, goal: str, *, task: AgentTask | None = None) -> ExecutionPlan:
        declared = task.metadata.get("steps") if task is not None else None
        if isinstance(declared, (list, tuple)) and declared:
            steps = []
            for index, item in enumerate(declared, 1):
                if isinstance(item, str) and item.strip(): steps.append(PlanStep(f"step-{index}", item.strip(), item.strip()))
                elif isinstance(item, dict):
                    objective = str(item.get("objective", "")).strip(); prompt = str(item.get("prompt", objective)).strip()
                    if objective and prompt: steps.append(PlanStep(str(item.get("id", f"step-{index}")), objective, prompt, tuple(item.get("required_capabilities", ())), tuple(item.get("preferred_capabilities", ())), item.get("agent_id"), item.get("capability_id"), str(item.get("action", "execute")), str(item.get("resource", "orchestration")), tuple(item.get("verification_contains", ())), item.get("role"), item.get("pole_id"), item.get("team_id"), tuple(item.get("depends_on", ())), item.get("capability_payload")))
            if steps: return ExecutionPlan(goal.strip(), "Plan déclaré explicitement par le contexte de tâche.", tuple(steps), "declared")
        return ExecutionPlan(goal.strip(), "Objectif normalisé en une étape exécutable sûre par défaut.", (PlanStep("step-1", goal.strip(), goal.strip()),))

    def revise(self, plan: ExecutionPlan, *, failed_step: str, failure: str, completed_results: tuple[tuple[str, str], ...] = ()) -> ExecutionPlan:
        raise ValueError(f"Automatic revision unavailable: step '{failed_step}' failed: {failure}")

class RuntimePlanner:
    def __init__(self, runtime, fallback: Planner | None = None) -> None: self.runtime = runtime; self.fallback = fallback or RuleBasedPlanner()
    def plan(self, goal: str, *, task: AgentTask | None = None) -> ExecutionPlan:
        if task is not None and task.metadata.get("steps"):
            return self.fallback.plan(goal, task=task)
        context = "" if task is None else f"\nRequired capabilities: {list(task.required_capabilities)}\nPreferred capabilities: {list(task.preferred_capabilities)}"
        available = task.metadata.get("available_capabilities", ()) if task is not None else ()
        if isinstance(available, (list, tuple)):
            available_context = f"\nAvailable executable capability IDs (use only these): {list(available)}"
        else:
            available_context = ""
        agents = task.metadata.get("available_agents", ()) if task is not None else ()
        if isinstance(agents, (list, tuple)) and agents:
            available_context += (
                "\nAvailable agents (role and required_capabilities must match one of them exactly, "
                f"otherwise use null and []): {json.dumps(list(agents), ensure_ascii=False)}"
            )
        prompt = (
            "Return ONLY valid JSON. Schema: {analysis:string,strategy:string,steps:[{id,objective,prompt,required_capabilities:[string],preferred_capabilities:[string],capability_id:string|null,capability_payload:any JSON value|null,action:string,resource:string,verification_contains:[string],role:string|null,pole_id:string|null,team_id:string|null}]}. "
            "Only set capability_id when one of the listed executable capability IDs is appropriate; otherwise set it to null and use an agent step. "
            "For a capability step, action must be 'execute' and capability_payload must be valid JSON matching that capability's input contract. "
            "The resource field does not grant permissions. Do not execute anything. "
            "Assign each step to the most appropriate organizational resource using capabilities, role, pole or team when useful. Goal: "
            + goal.strip() + context + available_context
        )
        try:
            payload = self._parse_json(self.runtime.chat(prompt, task_id=task.task_id if task else None))
            steps = tuple(PlanStep(str(x["id"]), str(x["objective"]), str(x["prompt"]), tuple(x.get("required_capabilities", ())), tuple(x.get("preferred_capabilities", ())), x.get("agent_id"), x.get("capability_id"), str(x.get("action", "execute")), str(x.get("resource", "orchestration")), tuple(x.get("verification_contains", ())), x.get("role"), x.get("pole_id"), x.get("team_id"), tuple(x.get("depends_on", ())), x.get("capability_payload")) for x in payload["steps"])
            return ExecutionPlan(goal.strip(), str(payload.get("analysis", "")), steps, str(payload.get("strategy", "model")))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError): return self.fallback.plan(goal, task=task)
    def revise(self, plan: ExecutionPlan, *, failed_step: str, failure: str, completed_results: tuple[tuple[str, str], ...] = ()) -> ExecutionPlan:
        previous = "\n".join(f"[{step_id}] {output}" for step_id, output in completed_results)
        prompt = (
            "Return ONLY valid JSON using the same execution-plan schema. "
            "Revise the plan after an intermediate verification failure. "
            "Preserve successful completed work, replace the failed step and affected downstream steps, "
            "and keep the remaining work minimal. Do not execute anything. "
            f"Original goal: {plan.goal}\nFailed step: {failed_step}\nFailure: {failure}\n"
            f"Completed results:\n{previous}"
        )
        try:
            raw = self.runtime.chat(prompt)
            payload = self._parse_json(raw)
            steps = tuple(
                PlanStep(
                    str(x["id"]), str(x["objective"]), str(x["prompt"]),
                    tuple(x.get("required_capabilities", ())),
                    tuple(x.get("preferred_capabilities", ())),
                    x.get("agent_id"), x.get("capability_id"),
                    str(x.get("action", "execute")), str(x.get("resource", "orchestration")),
                    tuple(x.get("verification_contains", ())), x.get("role"),
                    x.get("pole_id"), x.get("team_id"), tuple(x.get("depends_on", ())), x.get("capability_payload")
                )
                for x in payload["steps"]
            )
            return ExecutionPlan(plan.goal, str(payload.get("analysis", "")), steps, str(payload.get("strategy", "revision")))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self.fallback.revise(plan, failed_step=failed_step, failure=failure, completed_results=completed_results)

    @staticmethod
    def _parse_json(raw: str) -> dict:
        text = raw.strip(); text = re.sub(r"^```(?:json)?\s*", "", text); text = re.sub(r"\s*```$", "", text)
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start: raise ValueError("planner returned no JSON object")
        payload = json.loads(text[start:end + 1])
        if not isinstance(payload, dict) or not isinstance(payload.get("steps"), list) or not payload["steps"]: raise ValueError("planner returned an invalid plan")
        return payload

class ResourceResolver:
    def __init__(self, coordinator: AgentCoordinator) -> None: self.coordinator = coordinator

    def relax_unmatched(
        self,
        plan: ExecutionPlan,
        *,
        required_capabilities: tuple[str, ...] = (),
        default_agent_id: str | None = None,
    ) -> tuple[ExecutionPlan, tuple[str, ...]]:
        """Drop model-invented agent criteria that no active agent satisfies.

        Only plain agent steps are relaxed. Capability steps and requirements set
        by the caller stay strict, and no permission is ever granted here.
        """
        from jarvis.core import AgentSelectionCriteria

        assignment, lifecycle = self.coordinator.assignment, self.coordinator.lifecycle
        steps, relaxed = [], []
        for step in plan.steps:
            wanted_agent = step.agent_id or default_agent_id
            try:
                matches = any(
                    lifecycle.is_active(agent.id) and wanted_agent in (None, agent.id)
                    for agent in assignment.select(AgentSelectionCriteria(
                        role=step.role,
                        capabilities=step.required_capabilities,
                        pole_id=step.pole_id,
                        team_id=step.team_id,
                    ))
                )
            except (KeyError, LookupError, ValueError):
                matches = False
            if step.capability_id is None and not matches:
                known_agent = (
                    step.agent_id is not None
                    and assignment.registry.contains(step.agent_id)
                    and lifecycle.is_active(step.agent_id)
                )
                step = replace(
                    step,
                    agent_id=step.agent_id if known_agent else None,
                    role=None,
                    pole_id=None,
                    team_id=None,
                    required_capabilities=tuple(
                        item for item in step.required_capabilities if item in required_capabilities
                    ),
                )
                relaxed.append(step.id)
            steps.append(step)
        if not relaxed:
            return plan, ()
        return replace(plan, steps=tuple(steps)), tuple(relaxed)

    def resolve(self, plan: ExecutionPlan, *, default_agent_id: str | None = None) -> tuple[PlanStep, ...]:
        from jarvis.agents import AgentTask
        from jarvis.core import AgentSelectionCriteria

        resolved = []
        for step in plan.execution_order():
            task = AgentTask(task_id=f"{plan.goal[:32]}:{step.id}", required_capabilities=step.required_capabilities, preferred_capabilities=step.preferred_capabilities, role=step.role, pole_id=step.pole_id, team_id=step.team_id)
            selected_id = step.agent_id or default_agent_id
            if selected_id:
                selected = self.coordinator.assignment.registry.get(selected_id)
                if not self.coordinator.lifecycle.is_active(selected.id):
                    raise LookupError(f"Agent '{selected.id}' is not active for step '{step.id}'.")
                candidates = self.coordinator.assignment.select(
                AgentSelectionCriteria(
                    role=task.role,
                    capabilities=task.required_capabilities,
                    pole_id=task.pole_id,
                    team_id=task.team_id,
                )
            )
                if selected.id not in {candidate.id for candidate in candidates}:
                    raise LookupError(f"Agent '{selected.id}' does not satisfy resources for step '{step.id}'.")
            else:
                selected = self.coordinator.coordinate(task)
            resolved.append(PlanStep(step.id, step.objective, step.prompt, step.required_capabilities, step.preferred_capabilities, selected.id, step.capability_id, step.action, step.resource, step.verification_contains, step.role, step.pole_id, step.team_id, step.depends_on, step.capability_payload))
        return tuple(resolved)
