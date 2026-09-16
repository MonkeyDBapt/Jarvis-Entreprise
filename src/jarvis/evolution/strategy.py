"""Decision and strategy contracts for controlled JARVIS evolution.

This layer evaluates an explicit evolution plan and records a conservative,
reviewable decision. It never accepts, applies, executes, or mutates an
 evolution. Application remains a later, governed phase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .planning import EvolutionPlan, EvolutionRiskLevel


class EvolutionDecision(str, Enum):
    """Decision outcome produced by the strategy evaluator."""

    PROCEED = "proceed"
    REVIEW_REQUIRED = "review_required"
    DEFER = "defer"
    REJECT = "reject"


@dataclass(frozen=True)
class EvolutionStrategy:
    """A declarative execution strategy derived from a decision."""

    decision: EvolutionDecision
    rationale: str
    required_approvals: tuple[str, ...] = ()
    required_validations: tuple[str, ...] = ()
    rollback_strategy: str = ""

    def __post_init__(self) -> None:
        if not self.rationale.strip():
            raise ValueError("La justification de la stratégie ne peut pas être vide.")
        if not self.required_validations:
            raise ValueError("La stratégie doit définir au moins une validation.")
        if not self.rollback_strategy.strip():
            raise ValueError("La stratégie doit définir un retour arrière.")
        if self.decision is EvolutionDecision.REVIEW_REQUIRED and not self.required_approvals:
            raise ValueError("Une décision nécessitant une revue doit définir une approbation.")


@dataclass(frozen=True)
class EvolutionDecisionRecord:
    """Immutable record linking a plan to its evaluated strategy."""

    id: str
    plan_id: str
    decision: EvolutionDecision
    strategy: EvolutionStrategy
    affected_domains: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant de décision ne peut pas être vide.")
        if not self.plan_id.strip():
            raise ValueError("L'identifiant du plan ne peut pas être vide.")


class EvolutionStrategyEvaluator:
    """Derive a conservative decision from an already validated plan."""

    def decide(self, plan: EvolutionPlan, *, decision_id: str) -> EvolutionDecisionRecord:
        """Evaluate risk without accepting, applying or executing the plan.

        Critical or high-risk plans require explicit human/governance review.
        Medium-risk plans are deferred until their declared validations pass.
        Low-risk plans may proceed to the next governed phase, but are never
        applied by this evaluator.
        """
        highest_risk = max(
            (risk.level for risk in plan.risks),
            key=lambda level: {
                EvolutionRiskLevel.LOW: 0,
                EvolutionRiskLevel.MEDIUM: 1,
                EvolutionRiskLevel.HIGH: 2,
                EvolutionRiskLevel.CRITICAL: 3,
            }[level],
            default=EvolutionRiskLevel.LOW,
        )

        if highest_risk in (EvolutionRiskLevel.HIGH, EvolutionRiskLevel.CRITICAL):
            decision = EvolutionDecision.REVIEW_REQUIRED
            rationale = "Le niveau de risque exige une revue explicite avant toute évolution."
            approvals = ("evolution-governance",)
        elif highest_risk is EvolutionRiskLevel.MEDIUM:
            decision = EvolutionDecision.DEFER
            rationale = "Le niveau de risque impose de terminer les validations déclarées avant décision finale."
            approvals = ()
        else:
            decision = EvolutionDecision.PROCEED
            rationale = "Le plan ne présente pas de risque supérieur au niveau faible ; il peut passer à l'étape gouvernée suivante."
            approvals = ()

        strategy = EvolutionStrategy(
            decision=decision,
            rationale=rationale,
            required_approvals=approvals,
            required_validations=plan.validation_steps,
            rollback_strategy=plan.rollback_strategy,
        )
        return EvolutionDecisionRecord(
            id=decision_id,
            plan_id=plan.id,
            decision=decision,
            strategy=strategy,
            affected_domains=plan.impact.affected_domains,
        )
