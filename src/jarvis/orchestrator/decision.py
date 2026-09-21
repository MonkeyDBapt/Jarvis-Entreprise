"""Central request-decision layer for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .planning import ExecutionPlan
from jarvis.agents import AgentTask


class DecisionMode(StrEnum):
    """Execution mode selected before orchestration."""

    DIRECT = "direct"
    PLAN = "plan"


@dataclass(frozen=True, slots=True)
class Decision:
    """Normalized decision produced for one orchestration request."""

    mode: DecisionMode
    objective: str
    reason: str


class DecisionEngine:
    """Select direct execution or planning without executing the request.

    Explicit caller intent wins. Otherwise, task structure and clear multi-step
    language trigger planning; ordinary conversational requests stay direct.
    """

    _PLAN_MARKERS = (
        "étapes", "etapes", "étape", "etape", "puis", "ensuite",
        "d'abord", "dabord", "premièrement", "premierement",
        "deuxièmement", "deuxiemement", "planifie", "planifier",
        "organise", "organiser", "workflow", "processus",
        "steps", "then", "after that", "first", "second",
        "plan", "workflow",
    )

    def decide(
        self,
        message: str,
        *,
        explicit: bool | None = None,
        task: AgentTask | None = None,
        plan: ExecutionPlan | None = None,
    ) -> Decision:
        objective = message.strip()
        if not objective:
            raise ValueError("decision requires a non-empty message")

        if explicit is True:
            return Decision(DecisionMode.PLAN, objective, "planning explicitly requested")
        if explicit is False:
            return Decision(DecisionMode.DIRECT, objective, "direct execution explicitly requested")
        if plan is not None:
            return Decision(DecisionMode.PLAN, objective, "an execution plan was supplied")
        if task is not None:
            metadata_steps = task.metadata.get("steps")
            if task.required_capabilities or task.preferred_capabilities or metadata_steps:
                return Decision(DecisionMode.PLAN, objective, "task contains structured execution requirements")

        normalized = " ".join(objective.lower().split())
        if any(marker in normalized for marker in self._PLAN_MARKERS):
            return Decision(DecisionMode.PLAN, objective, "request contains explicit multi-step or planning intent")

        return Decision(DecisionMode.DIRECT, objective, "request is suitable for a single direct orchestration pass")
