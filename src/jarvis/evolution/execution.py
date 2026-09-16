"""Controlled execution contracts for JARVIS evolution.

Execution is deliberately separated from planning and decision evaluation.
Only an explicit ``proceed`` decision may reach the supplied application
handler, and every declared validation must pass first.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Iterable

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
        if self.status is not EvolutionExecutionStatus.FAILED_VALIDATION and self.validations_passed is False:
            raise ValueError("Une validation échouée doit utiliser le statut failed_validation.")


class EvolutionExecutor:
    """Apply an evolution only after decision and validation gates pass."""

    def execute(
        self,
        record: EvolutionDecisionRecord,
        *,
        execution_id: str,
        validations: Iterable[Callable[[], bool]],
        apply: Callable[[], None],
    ) -> EvolutionExecutionResult:
        """Execute once when explicitly allowed; otherwise remain inert.

        This executor does not grant permissions, bypass governance, retry an
        application, or perform implicit rollback. The supplied ``apply``
        callback is the only component allowed to mutate the target system.
        """
        if record.decision is not EvolutionDecision.PROCEED:
            return EvolutionExecutionResult(
                execution_id=execution_id,
                decision_id=record.id,
                plan_id=record.plan_id,
                status=EvolutionExecutionStatus.BLOCKED,
                applied=False,
                validations_passed=False,
                reason=f"Décision {record.decision.value}: exécution non autorisée à cette étape.",
            )

        validation_results = tuple(validation() for validation in validations)
        if not validation_results or not all(validation_results):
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
            reason="Les contrôles requis ont réussi et l'application a été exécutée une seule fois.",
        )
