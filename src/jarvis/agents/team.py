"""Dynamic, mission-scoped agent team composition.

The generator derives a temporary team from an already validated execution
plan and the existing resource resolver. It never creates agents, changes the
permanent organization, assigns capabilities, or grants permissions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Mapping, Sequence

from jarvis.core import AgentLifecycleManager, AgentRegistry

if TYPE_CHECKING:
    from jarvis.core import Agent
    from jarvis.orchestrator.planning import ExecutionPlan, PlanStep


class AgentTeamConflictError(ValueError):
    """The proposed mission team contains ambiguous responsibility ownership."""


@dataclass(frozen=True, slots=True)
class AgentResponsibility:
    step_id: str
    objective: str
    role: str | None
    required_capabilities: tuple[str, ...]
    depends_on: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AgentTeamAssignment:
    step_id: str
    agent_id: str
    role: str | None
    objective: str
    required_capabilities: tuple[str, ...]
    preferred_capabilities: tuple[str, ...]
    depends_on: tuple[str, ...]
    capability_id: str | None


@dataclass(frozen=True, slots=True)
class AgentTeamMember:
    agent_id: str
    name: str
    declared_role: str
    roles: tuple[str, ...]
    capabilities: tuple[str, ...]
    step_ids: tuple[str, ...]
    responsibilities: tuple[AgentResponsibility, ...]


@dataclass(frozen=True, slots=True)
class AgentTeamPlan:
    """Immutable team composition for one planned mission."""

    goal: str
    members: tuple[AgentTeamMember, ...]
    assignments: tuple[AgentTeamAssignment, ...]

    @property
    def agent_ids(self) -> tuple[str, ...]:
        return tuple(member.agent_id for member in self.members)

    def select_ready_wave(
        self,
        ready_steps: Sequence[PlanStep],
        *,
        limit: int,
    ) -> tuple[PlanStep, ...]:
        """Select a bounded wave without running one agent twice concurrently."""
        if limit < 1:
            raise ValueError("wave limit must be positive")
        assignments = {item.step_id: item for item in self.assignments}
        selected: list[PlanStep] = []
        selected_agents: set[str] = set()
        for step in ready_steps:
            assignment = assignments.get(step.id)
            if assignment is None:
                raise LookupError(f"No team assignment exists for step '{step.id}'.")
            if assignment.agent_id in selected_agents:
                continue
            selected.append(step)
            selected_agents.add(assignment.agent_id)
            if len(selected) >= limit:
                break
        if ready_steps and not selected:
            raise AgentTeamConflictError("No conflict-free execution wave could be composed.")
        return tuple(selected)

    def to_metadata(self) -> dict[str, object]:
        """Return a bounded-JSON-compatible representation for mission storage."""
        return {
            "version": 1,
            "goal": self.goal,
            "members": [
                {
                    "agent_id": member.agent_id,
                    "name": member.name,
                    "declared_role": member.declared_role,
                    "roles": list(member.roles),
                    "capabilities": list(member.capabilities),
                    "step_ids": list(member.step_ids),
                    "responsibilities": [
                        {
                            "step_id": item.step_id,
                            "objective": item.objective,
                            "role": item.role,
                            "required_capabilities": list(item.required_capabilities),
                            "depends_on": list(item.depends_on),
                        }
                        for item in member.responsibilities
                    ],
                }
                for member in self.members
            ],
            "assignments": [
                {
                    "step_id": item.step_id,
                    "agent_id": item.agent_id,
                    "role": item.role,
                    "objective": item.objective,
                    "required_capabilities": list(item.required_capabilities),
                    "preferred_capabilities": list(item.preferred_capabilities),
                    "depends_on": list(item.depends_on),
                    "capability_id": item.capability_id,
                }
                for item in self.assignments
            ],
        }


class AgentTeamGenerator:
    """Compose a temporary mission team from existing, active agent definitions."""

    def __init__(
        self,
        registry: AgentRegistry,
        lifecycle: AgentLifecycleManager,
    ) -> None:
        self.registry = registry
        self.lifecycle = lifecycle

    def generate(
        self,
        plan: ExecutionPlan,
        resolved_steps: Mapping[str, PlanStep],
    ) -> AgentTeamPlan:
        """Validate and consolidate per-step resource assignments into a team."""
        expected_ids = {step.id for step in plan.steps}
        if set(resolved_steps) != expected_ids:
            raise ValueError("resolved steps must match the execution plan exactly")

        members: dict[str, dict[str, object]] = {}
        role_owners: dict[str, str] = {}
        assignments: list[AgentTeamAssignment] = []

        for step in plan.execution_order():
            resolved = resolved_steps[step.id]
            if not resolved.agent_id:
                raise LookupError(f"No agent was resolved for step '{step.id}'.")
            agent = self.registry.get(resolved.agent_id)
            if not self.lifecycle.is_active(agent.id):
                raise LookupError(
                    f"Agent '{agent.id}' is unavailable for mission step '{step.id}'."
                )

            declared_capabilities = set(agent.capabilities)
            missing = set(step.required_capabilities) - declared_capabilities
            if step.capability_id is not None and step.capability_id not in declared_capabilities:
                missing.add(step.capability_id)
            if missing:
                raise LookupError(
                    f"Agent '{agent.id}' lacks required capabilities for step "
                    f"'{step.id}': {', '.join(sorted(missing))}."
                )

            role = step.role.strip() if isinstance(step.role, str) and step.role.strip() else None
            if role is not None:
                role_key = role.casefold()
                previous_owner = role_owners.get(role_key)
                if previous_owner is not None and previous_owner != agent.id:
                    raise AgentTeamConflictError(
                        f"Responsibility role '{role}' is assigned to both "
                        f"'{previous_owner}' and '{agent.id}'."
                    )
                role_owners[role_key] = agent.id

            responsibility = AgentResponsibility(
                step_id=step.id,
                objective=step.objective,
                role=role,
                required_capabilities=tuple(step.required_capabilities),
                depends_on=tuple(step.depends_on),
            )
            member = members.setdefault(
                agent.id,
                {
                    "agent": agent,
                    "roles": [],
                    "step_ids": [],
                    "responsibilities": [],
                },
            )
            if role is not None and role not in member["roles"]:
                member["roles"].append(role)
            member["step_ids"].append(step.id)
            member["responsibilities"].append(responsibility)

            assignments.append(
                AgentTeamAssignment(
                    step_id=step.id,
                    agent_id=agent.id,
                    role=role,
                    objective=step.objective,
                    required_capabilities=tuple(step.required_capabilities),
                    preferred_capabilities=tuple(step.preferred_capabilities),
                    depends_on=tuple(step.depends_on),
                    capability_id=step.capability_id,
                )
            )

        team_members = tuple(
            AgentTeamMember(
                agent_id=agent_id,
                name=str(data["agent"].name),
                declared_role=str(data["agent"].role),
                roles=tuple(data["roles"]),
                capabilities=tuple(data["agent"].capabilities),
                step_ids=tuple(data["step_ids"]),
                responsibilities=tuple(data["responsibilities"]),
            )
            for agent_id, data in members.items()
        )
        return AgentTeamPlan(
            goal=plan.goal,
            members=team_members,
            assignments=tuple(assignments),
        )


__all__ = [
    "AgentResponsibility",
    "AgentTeamAssignment",
    "AgentTeamConflictError",
    "AgentTeamGenerator",
    "AgentTeamMember",
    "AgentTeamPlan",
]
