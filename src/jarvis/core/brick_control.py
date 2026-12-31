"""Permission and autonomy control for specialized brick execution."""

from __future__ import annotations

from typing import Any

from .authorization import AuthorizationEvaluator, AuthorizationRequest
from .autonomy import AutonomyPolicy
from .brick_integration import SpecializedBrickIntegration
from .control import ControlDecision, ControlEvaluator, ControlOutcome
from .permission_assignment import PermissionAssignmentRegistry
from .security import SecurityController


class SpecializedBrickControl:
    """Enforce authorization and autonomy before specialized brick execution.

    A registered brick is not executable merely because it has an adapter.
    Authorization is evaluated first and the autonomy policy is then used to
    determine whether execution may proceed without human control.
    """

    def __init__(
        self,
        integration: SpecializedBrickIntegration,
        permission_registry: PermissionAssignmentRegistry | SecurityController,
    ) -> None:
        if not isinstance(integration, SpecializedBrickIntegration):
            raise TypeError("integration must be a SpecializedBrickIntegration")
        if not isinstance(permission_registry, (PermissionAssignmentRegistry, SecurityController)):
            raise TypeError(
                "permission_registry must be a PermissionAssignmentRegistry or SecurityController"
            )
        self.integration = integration
        self.authorization = AuthorizationEvaluator(permission_registry)

    @staticmethod
    def _request(
        subject_id: str, brick_id: str, capability_id: str
    ) -> AuthorizationRequest:
        return AuthorizationRequest(
            subject_id=subject_id,
            action="execute",
            resource=f"brick:{brick_id}:capability:{capability_id}",
            scope=f"brick:{brick_id}",
        )

    def evaluate(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        autonomy_policy: AutonomyPolicy | None = None,
    ) -> ControlDecision:
        """Return the authorization/control decision without executing."""
        self.integration.brick_registry.get(brick_id)
        request = self._request(subject_id, brick_id, capability_id)
        authorization = self.authorization.evaluate(request)
        return ControlEvaluator.evaluate(authorization, autonomy_policy)

    def can_execute(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        autonomy_policy: AutonomyPolicy | None = None,
    ) -> bool:
        """Return whether execution is authorized and autonomous."""
        brick = self.integration.brick_registry.get(brick_id)
        if capability_id not in brick.capabilities or not self.integration.has_adapter(brick_id):
            return False
        decision = self.evaluate(
            subject_id, brick_id, capability_id, autonomy_policy
        )
        return decision.outcome == ControlOutcome.AUTONOMOUS

    def execute(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        payload: Any = None,
        autonomy_policy: AutonomyPolicy | None = None,
    ) -> Any:
        """Execute only when permission and autonomous control both allow it."""
        brick = self.integration.brick_registry.get(brick_id)
        if capability_id not in brick.capabilities:
            raise ValueError(
                f"La capacité '{capability_id}' n'est pas déclarée par la brique '{brick_id}'."
            )
        if not self.integration.has_adapter(brick_id):
            raise LookupError(
                f"Aucun adaptateur n'est enregistré pour la brique '{brick_id}'."
            )
        decision = self.evaluate(
            subject_id, brick_id, capability_id, autonomy_policy
        )
        if decision.outcome == ControlOutcome.DENIED:
            raise PermissionError(decision.authorization.reason)
        if decision.outcome != ControlOutcome.AUTONOMOUS:
            raise PermissionError(
                "Exécution bloquée : un contrôle humain est requis avant l'action."
            )
        return self.integration.execute(brick_id, capability_id, payload)
