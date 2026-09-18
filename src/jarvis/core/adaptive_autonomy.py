"""Adaptive autonomy evaluation for JARVIS Enterprise.

Adaptive autonomy can only reduce the autonomy already permitted by explicit
authorization, configured policy, demonstrated competence and execution
context. It never grants a permission and never bypasses human control.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .authorization import AuthorizationDecision
from .autonomy import AutonomyLevel, AutonomyPolicy


class RiskLevel(IntEnum):
    """Ordered execution risk used to cap autonomous behavior."""

    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass(frozen=True)
class CompetenceEvidence:
    """Validated execution history used as evidence of demonstrated competence."""

    subject_id: str
    capability_id: str
    validated_runs: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    consecutive_successes: int = 0

    def __post_init__(self) -> None:
        if not self.subject_id.strip() or not self.capability_id.strip():
            raise ValueError("subject_id and capability_id must be non-empty")
        for name in ("validated_runs", "successful_runs", "failed_runs", "consecutive_successes"):
            value = getattr(self, name)
            if not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.successful_runs > self.validated_runs:
            raise ValueError("successful_runs cannot exceed validated_runs")
        if self.failed_runs > self.validated_runs:
            raise ValueError("failed_runs cannot exceed validated_runs")
        if self.consecutive_successes > self.successful_runs:
            raise ValueError("consecutive_successes cannot exceed successful_runs")

    @property
    def success_rate(self) -> float:
        if self.validated_runs == 0:
            return 0.0
        return self.successful_runs / self.validated_runs


@dataclass(frozen=True)
class AutonomyContext:
    """Contextual constraints that can only lower the autonomy ceiling."""

    risk: RiskLevel = RiskLevel.LOW
    sensitive: bool = False
    reversible: bool = True
    bounded_scope: bool = True
    require_human_approval: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.risk, RiskLevel):
            raise TypeError("risk must be a RiskLevel")
        for name in ("sensitive", "reversible", "bounded_scope", "require_human_approval"):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool")


@dataclass(frozen=True)
class AutonomyThresholds:
    """Configurable evidence thresholds for progressive autonomy."""

    supervised_validations: int = 1
    bounded_validations: int = 3
    bounded_success_rate: float = 0.80
    delegated_validations: int = 10
    delegated_success_rate: float = 0.90
    delegated_consecutive_successes: int = 5

    def __post_init__(self) -> None:
        for name in ("supervised_validations", "bounded_validations", "delegated_validations", "delegated_consecutive_successes"):
            value = getattr(self, name)
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("bounded_success_rate", "delegated_success_rate"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.bounded_validations < self.supervised_validations:
            raise ValueError("bounded_validations must be >= supervised_validations")
        if self.delegated_validations < self.bounded_validations:
            raise ValueError("delegated_validations must be >= bounded_validations")


@dataclass(frozen=True)
class AdaptiveAutonomyResult:
    """Resolved autonomy policy plus the constraints that determined it."""

    policy: AutonomyPolicy
    competence_level: AutonomyLevel
    risk_ceiling: AutonomyLevel
    context_ceiling: AutonomyLevel
    authorized: bool
    reason: str


class AdaptiveAutonomyEvaluator:
    """Resolve autonomy without ever increasing an existing safety boundary."""

    def __init__(self, thresholds: AutonomyThresholds | None = None) -> None:
        self.thresholds = thresholds or AutonomyThresholds()

    def evaluate(
        self,
        authorization: AuthorizationDecision,
        evidence: CompetenceEvidence,
        context: AutonomyContext,
        *,
        configured_max_level: AutonomyLevel = AutonomyLevel.DELEGATED,
    ) -> AdaptiveAutonomyResult:
        if not isinstance(authorization, AuthorizationDecision):
            raise TypeError("authorization must be an AuthorizationDecision")
        if not isinstance(evidence, CompetenceEvidence):
            raise TypeError("evidence must be a CompetenceEvidence")
        if not isinstance(context, AutonomyContext):
            raise TypeError("context must be an AutonomyContext")
        if not isinstance(configured_max_level, AutonomyLevel):
            raise TypeError("configured_max_level must be an AutonomyLevel")
        if evidence.subject_id != authorization.request.subject_id:
            raise ValueError("competence subject does not match authorization subject")

        if not authorization.allowed:
            return self._result(
                evidence.subject_id, AutonomyLevel.NONE, AutonomyLevel.NONE,
                AutonomyLevel.NONE, False,
                "Permission refusée : l'autonomie ne peut jamais accorder un accès.",
            )

        competence = self._competence_level(evidence)
        risk_ceiling = self._risk_ceiling(context.risk)
        context_ceiling = self._context_ceiling(context)
        level = min(configured_max_level, competence, risk_ceiling, context_ceiling)
        reason = (
            "Autonomie résolue par le minimum entre permission, compétence "
            "démontrée, risque, contexte et plafond configuré."
        )
        if context.require_human_approval:
            level = min(level, AutonomyLevel.SUPERVISED)
            reason = "Validation humaine explicitement requise par le contexte."
        if context.sensitive:
            reason += " Contexte sensible : plafond de sécurité appliqué."
        if not context.reversible:
            reason += " Action non réversible : plafond de sécurité appliqué."

        return self._result(
            evidence.subject_id, level, competence, risk_ceiling, True, reason,
            context_ceiling=context_ceiling,
        )

    def _competence_level(self, evidence: CompetenceEvidence) -> AutonomyLevel:
        t = self.thresholds
        if evidence.validated_runs < t.supervised_validations:
            return AutonomyLevel.ASSISTED
        if (
            evidence.validated_runs >= t.delegated_validations
            and evidence.success_rate >= t.delegated_success_rate
            and evidence.consecutive_successes >= t.delegated_consecutive_successes
            and evidence.failed_runs == 0
        ):
            return AutonomyLevel.DELEGATED
        if (
            evidence.validated_runs >= t.bounded_validations
            and evidence.success_rate >= t.bounded_success_rate
        ):
            return AutonomyLevel.BOUNDED
        return AutonomyLevel.SUPERVISED

    @staticmethod
    def _risk_ceiling(risk: RiskLevel) -> AutonomyLevel:
        return {
            RiskLevel.LOW: AutonomyLevel.DELEGATED,
            RiskLevel.MEDIUM: AutonomyLevel.BOUNDED,
            RiskLevel.HIGH: AutonomyLevel.SUPERVISED,
            RiskLevel.CRITICAL: AutonomyLevel.ASSISTED,
        }[risk]

    @staticmethod
    def _context_ceiling(context: AutonomyContext) -> AutonomyLevel:
        level = AutonomyLevel.DELEGATED
        if context.sensitive or not context.reversible:
            level = min(level, AutonomyLevel.SUPERVISED)
        if not context.bounded_scope:
            level = min(level, AutonomyLevel.SUPERVISED)
        if context.require_human_approval:
            level = min(level, AutonomyLevel.SUPERVISED)
        return level

    @staticmethod
    def _result(
        subject_id: str,
        level: AutonomyLevel,
        competence: AutonomyLevel,
        risk_ceiling: AutonomyLevel,
        authorized: bool,
        reason: str,
        *,
        context_ceiling: AutonomyLevel = AutonomyLevel.DELEGATED,
    ) -> AdaptiveAutonomyResult:
        return AdaptiveAutonomyResult(
            policy=AutonomyPolicy(subject_id, level),
            competence_level=competence,
            risk_ceiling=risk_ceiling,
            context_ceiling=context_ceiling,
            authorized=authorized,
            reason=reason,
        )
