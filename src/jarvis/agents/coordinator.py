"""Objective-based agent selection and coordination for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass, field

from jarvis.core import Agent, AgentAssignmentManager, AgentLifecycleManager, AgentSelectionCriteria


@dataclass(frozen=True)
class AgentTask:
    """Declarative objective used to resolve an operational agent."""

    task_id: str
    required_capabilities: tuple[str, ...] = ()
    preferred_capabilities: tuple[str, ...] = ()
    role: str | None = None
    pole_id: str | None = None
    team_id: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentAssignmentPlan:
    """Deterministic result of agent/resource coordination."""

    task: AgentTask
    agent: Agent
    score: int


class AgentCoordinator:
    """Select the most suitable active registered agent for an objective."""

    def __init__(
        self,
        assignment: AgentAssignmentManager,
        lifecycle: AgentLifecycleManager,
    ) -> None:
        self.assignment = assignment
        self.lifecycle = lifecycle

    def plan(self, task: AgentTask) -> AgentAssignmentPlan:
        """Resolve one active agent using hard requirements then preferences."""
        criteria = AgentSelectionCriteria(
            role=task.role,
            capabilities=task.required_capabilities,
            pole_id=task.pole_id,
            team_id=task.team_id,
        )
        candidates = [
            agent
            for agent in self.assignment.select(criteria)
            if self.lifecycle.is_active(agent.id)
        ]
        if not candidates:
            raise LookupError(
                f"Aucun agent actif ne satisfait les exigences de la tâche '{task.task_id}'."
            )

        preferred = set(task.preferred_capabilities)
        ranked = sorted(
            candidates,
            key=lambda agent: (
                len(preferred.intersection(agent.capabilities)),
                len(agent.capabilities),
                agent.id,
            ),
            reverse=True,
        )
        selected = ranked[0]
        score = len(preferred.intersection(selected.capabilities))
        return AgentAssignmentPlan(task=task, agent=selected, score=score)

    def coordinate(self, task: AgentTask) -> Agent:
        """Return the selected agent for direct orchestration use."""
        return self.plan(task).agent
