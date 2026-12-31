"""Permission and autonomy control for specialized brick execution."""

from __future__ import annotations

from typing import Any

from .authorization import AuthorizationEvaluator, AuthorizationRequest
from .autonomy import AutonomyPolicy
from .brick_integration import SpecializedBrickIntegration
from .control import ControlDecision, ControlEvaluator, ControlOutcome
from .permission_assignment import PermissionAssignmentRegistry
from .security import ApprovalRequiredError, SecurityController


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
        self.authorization_source = permission_registry
        self.authorization = AuthorizationEvaluator(permission_registry)

    @staticmethod
    def _request(
        subject_id: str, brick_id: str, capability_id: str,
        subject_type: str = "principal",
    ) -> AuthorizationRequest:
        return AuthorizationRequest(
            subject_id=subject_id,
            action="execute",
            resource=f"brick:{brick_id}:capability:{capability_id}",
            scope=f"brick:{brick_id}",
            subject_type=subject_type,
        )

    def evaluate(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        autonomy_policy: AutonomyPolicy | None = None,
        *,
        subject_type: str = "principal",
    ) -> ControlDecision:
        """Return the authorization/control decision without executing."""
        self.integration.brick_registry.get(brick_id)
        request = self._request(subject_id, brick_id, capability_id, subject_type)
        authorization = self.authorization.evaluate(request)
        return ControlEvaluator.evaluate(authorization, autonomy_policy)

    def can_execute(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        autonomy_policy: AutonomyPolicy | None = None,
        *,
        subject_type: str = "principal",
    ) -> bool:
        """Return whether execution is authorized and autonomous."""
        brick = self.integration.brick_registry.get(brick_id)
        if capability_id not in brick.capabilities or not self.integration.has_adapter(brick_id):
            return False
        decision = self.evaluate(
            subject_id, brick_id, capability_id, autonomy_policy,
            subject_type=subject_type,
        )
        return decision.outcome == ControlOutcome.AUTONOMOUS

    def execute(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        payload: Any = None,
        autonomy_policy: AutonomyPolicy | None = None,
        *,
        subject_type: str = "principal",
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
            subject_id, brick_id, capability_id, autonomy_policy,
            subject_type=subject_type,
        )
        resource = f"brick:{brick_id}:capability:{capability_id}"
        if isinstance(self.authorization_source, SecurityController):
            security = self.authorization_source
            scope = f"brick:{brick_id}"
            if decision.outcome == ControlOutcome.DENIED:
                if security.persistent:
                    pending = security.request_approval(
                        subject_id,
                        "execute",
                        resource,
                        subject_type=subject_type,
                        scope=scope,
                        requested_by=subject_id,
                        reason="Autorisation explicite absente pour cette brique spécialisée.",
                        kind="permission",
                    )
                    raise ApprovalRequiredError(pending["request_id"])
                # In-memory mode still records the denied final authorization.
                security.authorize(
                    subject_id, "execute", resource,
                    subject_type=subject_type, scope=scope, consume=False,
                )
                raise PermissionError(decision.authorization.reason)

            if decision.requires_human_control:
                if security.persistent and security.consume_action_approval(
                    subject_id, "execute", resource,
                    subject_type=subject_type, scope=scope,
                ):
                    # The action approval is consumed first; permission is then
                    # re-checked and consumed at the final dispatch boundary.
                    security.authorize(
                        subject_id, "execute", resource,
                        subject_type=subject_type, scope=scope, consume=True,
                    )
                elif security.persistent:
                    pending = security.request_approval(
                        subject_id,
                        "execute",
                        resource,
                        subject_type=subject_type,
                        scope=scope,
                        requested_by=subject_id,
                        reason="L'autonomie configurée exige une validation humaine explicite.",
                        kind="action",
                    )
                    raise ApprovalRequiredError(pending["request_id"])
                else:
                    raise PermissionError(
                        "L'exécution de cette brique nécessite une validation ou une supervision humaine."
                    )
            else:
                # Re-check and consume a one-time grant at the final execution boundary.
                security.authorize(
                    subject_id, "execute", resource,
                    subject_type=subject_type, scope=scope, consume=True,
                )
        else:
            if decision.outcome == ControlOutcome.DENIED:
                raise PermissionError(decision.authorization.reason)
            if decision.outcome != ControlOutcome.AUTONOMOUS:
                raise PermissionError(
                    "Exécution bloquée : un contrôle humain est requis avant l'action."
                )
        return self.integration.execute(brick_id, capability_id, payload)
