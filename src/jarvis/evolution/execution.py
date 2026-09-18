"""Controlled execution contracts for JARVIS evolution.

Execution is deliberately separated from planning and decision evaluation.
Only an explicit ``proceed`` decision may reach the supplied application
handler, after an explicit governance/control gate and all validations pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Iterable

from .governance import EvolutionApproval, is_valid_for_plan
from .strategy import EvolutionDecision, EvolutionDecisionRecord


class EvolutionExecutionStatus(str, Enum):
    """Outcome of a controlled evolution execution attempt."""

    EXECUTED = "executed"
    BLOCKED = "blocked"
    FAILED_VALIDATION = "failed_validation"


@dataclass(frozen=True)
class EvolutionExecutionResult:
    """Immutable result of an execution attempt."""

    execution_id: str
    decision_id: str
    plan_id: str
    status: EvolutionExecutionStatus
    applied: bool
    validations_passed: bool
    reason: str

    def __post_init__(self) -> None:
        if not self.execution_id.strip():
            raise ValueError("L'identifiant d'exécution ne peut pas être vide.")
        if not self.decision_id.strip():
            raise ValueError("L'identifiant de décision ne peut pas être vide.")
        if not self.plan_id.strip():
            raise ValueError("L'identifiant du plan ne peut pas être vide.")
        if not self.reason.strip():
            raise ValueError("La justification du résultat ne peut pas être vide.")
        if self.status is EvolutionExecutionStatus.EXECUTED and not self.applied:
            raise ValueError("Une exécution réussie doit être marquée comme appliquée.")
        if self.status is EvolutionExecutionStatus.FAILED_VALIDATION and self.validations_passed:
            raise ValueError("Une validation échouée ne peut pas être marquée comme réussie.")


class EvolutionExecutor:
    """Apply an evolution only after decision, control and validation gates pass."""

    def execute(
        self,
        record: EvolutionDecisionRecord,
        *,
        execution_id: str,
        control_check: Callable[[], bool],
        validations: Iterable[Callable[[], bool]],
        approval: EvolutionApproval | None = None,
        apply: Callable[[], None],
    ) -> EvolutionExecutionResult:
        """Execute once when explicitly allowed; otherwise remain inert.

        The control gate is supplied by the existing permission/autonomy/
        governance layer. This executor never grants authority, bypasses
        governance, retries an application, or performs implicit rollback.
        """
        if record.decision is EvolutionDecision.REVIEW_REQUIRED and not is_valid_for_plan(approval, record.plan_id):
            return EvolutionExecutionResult(
                execution_id=execution_id,
                decision_id=record.id,
                plan_id=record.plan_id,
                status=EvolutionExecutionStatus.BLOCKED,
                applied=False,
                validations_passed=False,
                reason="Une approbation explicite et liée au plan est requise pour cette évolution.",
            )

        if record.decision not in (EvolutionDecision.PROCEED, EvolutionDecision.REVIEW_REQUIRED):
            return EvolutionExecutionResult(
                execution_id=execution_id,
                decision_id=record.id,
                plan_id=record.plan_id,
                status=EvolutionExecutionStatus.BLOCKED,
                applied=False,
                validations_passed=False,
                reason=f"Décision {record.decision.value}: exécution non autorisée à cette étape.",
            )

        if not control_check():
            return EvolutionExecutionResult(
                execution_id=execution_id,
                decision_id=record.id,
                plan_id=record.plan_id,
                status=EvolutionExecutionStatus.BLOCKED,
                applied=False,
                validations_passed=False,
                reason="Le contrôle de gouvernance/autorisation a refusé l'exécution.",
            )

        validation_results = tuple(validation() for validation in validations)
        required_validation_count = len(record.strategy.required_validations)
        if len(validation_results) != required_validation_count or not validation_results or not all(validation_results):
            return EvolutionExecutionResult(
                execution_id=execution_id,
                decision_id=record.id,
                plan_id=record.plan_id,
                status=EvolutionExecutionStatus.FAILED_VALIDATION,
                applied=False,
                validations_passed=False,
                reason="Toutes les validations déclarées doivent réussir avant application.",
            )

        apply()
        return EvolutionExecutionResult(
            execution_id=execution_id,
            decision_id=record.id,
            plan_id=record.plan_id,
            status=EvolutionExecutionStatus.EXECUTED,
            applied=True,
            validations_passed=True,
            reason="Contrôle et validations réussis ; application exécutée une seule fois.",
        )
