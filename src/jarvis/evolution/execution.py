"""Controlled execution contracts for JARVIS evolution.

Execution is deliberately narrower than planning and decision-making:
only an explicit ``proceed`` decision may reach an executor, declared
validations must be satisfied, and every applied change must provide a
rollback operation. A failed execution rolls back already-applied changes
in reverse order.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Protocol

from .planning import EvolutionPlan
from .strategy import EvolutionDecision, EvolutionDecisionRecord


class EvolutionExecutionStatus(str, Enum):
    """Lifecycle state of a controlled execution attempt."""

    APPLIED = "applied"
    BLOCKED = "blocked"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


Rollback = Callable[[], None]


class EvolutionChangeExecutor(Protocol):
    """Adapter capable of applying one declared plan change."""

    def apply(self, change: str) -> Rollback:
        """Apply one change and return its compensating rollback action."""


@dataclass(frozen=True)
class EvolutionExecutionRecord:
    """Immutable audit result for one controlled execution attempt."""

    execution_id: str
    decision_id: str
    plan_id: str
    status: EvolutionExecutionStatus
    applied_changes: tuple[str, ...] = ()
    rollback_performed: bool = False
    error: str = ""


class EvolutionExecutor:
    """Execute only decisions that have crossed the evolution boundary."""

    def execute(
        self,
        plan: EvolutionPlan,
        decision: EvolutionDecisionRecord,
        *,
        execution_id: str,
        completed_validations: frozenset[str] = frozenset(),
        executor: EvolutionChangeExecutor,
    ) -> EvolutionExecutionRecord:
        """Apply a plan through an explicit adapter with transactional rollback.

        The executor never interprets arbitrary text as code. It delegates each
        declared change to the supplied adapter, making concrete mutations an
        explicit integration concern rather than an implicit side effect.
        """
        if decision.plan_id != plan.id:
            return EvolutionExecutionRecord(
                execution_id=execution_id,
                decision_id=decision.id,
                plan_id=plan.id,
                status=EvolutionExecutionStatus.BLOCKED,
                error="La décision ne correspond pas au plan fourni.",
            )

        if decision.decision is not EvolutionDecision.PROCEED:
            return EvolutionExecutionRecord(
                execution_id=execution_id,
                decision_id=decision.id,
                plan_id=plan.id,
                status=EvolutionExecutionStatus.BLOCKED,
                error="L'exécution exige une décision explicite 'proceed'.",
            )

        missing_validations = tuple(
            validation
            for validation in decision.strategy.required_validations
            if validation not in completed_validations
        )
        if missing_validations:
            return EvolutionExecutionRecord(
                execution_id=execution_id,
                decision_id=decision.id,
                plan_id=plan.id,
                status=EvolutionExecutionStatus.BLOCKED,
                error="Validations manquantes : " + ", ".join(missing_validations),
            )

        rollbacks: list[Rollback] = []
        applied: list[str] = []
        try:
            for change in plan.changes:
                rollback = executor.apply(change)
                if not callable(rollback):
                    raise TypeError("L'adaptateur doit retourner une action de rollback appelable.")
                rollbacks.append(rollback)
                applied.append(change)
        except Exception as exc:
            rollback_failed = False
            for rollback in reversed(rollbacks):
                try:
                    rollback()
                except Exception:
                    rollback_failed = True
            return EvolutionExecutionRecord(
                execution_id=execution_id,
                decision_id=decision.id,
                plan_id=plan.id,
                status=(
                    EvolutionExecutionStatus.FAILED
                    if rollback_failed
                    else EvolutionExecutionStatus.ROLLED_BACK
                ),
                applied_changes=tuple(applied),
                rollback_performed=bool(rollbacks),
                error=str(exc),
            )

        return EvolutionExecutionRecord(
            execution_id=execution_id,
            decision_id=decision.id,
            plan_id=plan.id,
            status=EvolutionExecutionStatus.APPLIED,
            applied_changes=tuple(applied),
        )
