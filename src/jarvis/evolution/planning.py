"""Planning contracts for controlled JARVIS evolution.

Planning turns an identified evolution need into an inert, explicit plan.
It analyses impact, dependencies and risks and records validation requirements,
without applying or executing any change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .needs import EvolutionNeed


class EvolutionRiskLevel(str, Enum):
    """Qualitative risk level attached to a planned evolution."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class EvolutionRisk:
    """A concrete risk and its planned mitigation."""

    description: str
    level: EvolutionRiskLevel
    mitigation: str

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValueError("La description du risque ne peut pas être vide.")
        if not self.mitigation.strip():
            raise ValueError("La mitigation du risque ne peut pas être vide.")


@dataclass(frozen=True)
class EvolutionImpact:
    """Expected impact of a planned evolution."""

    summary: str
    affected_domains: tuple[str, ...] = ()
    compatibility_constraints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.summary.strip():
            raise ValueError("Le résumé d'impact ne peut pas être vide.")


@dataclass(frozen=True)
class EvolutionPlan:
    """A complete, inert plan for a possible evolution."""

    id: str
    need_id: str
    title: str
    objective: str
    analysis: str
    impact: EvolutionImpact
    dependencies: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    risks: tuple[EvolutionRisk, ...] = field(default_factory=tuple)
    validation_steps: tuple[str, ...] = ()
    rollback_strategy: str = ""

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant du plan ne peut pas être vide.")
        if not self.need_id.strip():
            raise ValueError("L'identifiant du besoin ne peut pas être vide.")
        if not self.title.strip():
            raise ValueError("Le titre du plan ne peut pas être vide.")
        if not self.objective.strip():
            raise ValueError("L'objectif du plan ne peut pas être vide.")
        if not self.analysis.strip():
            raise ValueError("L'analyse du plan ne peut pas être vide.")
        if not self.changes:
            raise ValueError("Un plan doit contenir au moins un changement prévu.")
        if not self.validation_steps:
            raise ValueError("Un plan doit contenir au moins une étape de validation.")
        if not self.rollback_strategy.strip():
            raise ValueError("Un plan doit définir une stratégie de retour arrière.")


@dataclass(frozen=True)
class EvolutionPlanningInput:
    """Explicit planning information supplied for an evolution need."""

    objective: str
    analysis: str
    impact: EvolutionImpact
    dependencies: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    risks: tuple[EvolutionRisk, ...] = field(default_factory=tuple)
    validation_steps: tuple[str, ...] = ()
    rollback_strategy: str = ""


class EvolutionPlanner:
    """Build inert evolution plans from already detected needs."""

    def plan(
        self,
        need: EvolutionNeed,
        planning: EvolutionPlanningInput,
        *,
        plan_id: str,
    ) -> EvolutionPlan:
        """Create a plan without accepting, applying or executing an evolution."""
        return EvolutionPlan(
            id=plan_id,
            need_id=need.id,
            title=need.title,
            objective=planning.objective,
            analysis=planning.analysis,
            impact=planning.impact,
            dependencies=planning.dependencies,
            changes=planning.changes,
            risks=planning.risks,
            validation_steps=planning.validation_steps,
            rollback_strategy=planning.rollback_strategy,
        )
