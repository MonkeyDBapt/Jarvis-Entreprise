"""Specialized-brick orchestration boundary for JARVIS Enterprise."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .maf_orchestrator import JarvisOrchestrator

if TYPE_CHECKING:
    from jarvis.core import (
        AutonomyPolicy,
        PermissionAssignmentRegistry,
        SpecializedBrick,
        SpecializedBrickControl,
        SpecializedBrickIntegration,
        SpecializedBrickRegistry,
    )
    from jarvis.interfaces.brick import SpecializedBrickAdapter


class SpecializedBrickOrchestrator(JarvisOrchestrator):
    """JARVIS orchestrator extended with the Phase 13 specialized-brick boundary.

    Specialized bricks remain behind their registry, adapter and control
    abstractions. The MAF/Hermes execution path is unchanged; brick execution
    is exposed as a separate controlled orchestration operation.
    """

    def __init__(
        self,
        *args: Any,
        brick_registry: "SpecializedBrickRegistry | None" = None,
        brick_integration: "SpecializedBrickIntegration | None" = None,
        brick_control: "SpecializedBrickControl | None" = None,
        permission_registry: "PermissionAssignmentRegistry | None" = None,
        **kwargs: Any,
    ) -> None:
        from jarvis.core import (
            SpecializedBrickControl,
            SpecializedBrickIntegration,
            SpecializedBrickRegistry,
        )

        super().__init__(*args, permission_registry=permission_registry, **kwargs)
        if brick_registry is None:
            self.brick_registry = (
                brick_integration.brick_registry
                if brick_integration is not None
                else SpecializedBrickRegistry()
            )
        else:
            self.brick_registry = brick_registry
        if brick_integration is None:
            self.brick_integration = SpecializedBrickIntegration(self.brick_registry)
        else:
            if brick_integration.brick_registry is not self.brick_registry:
                raise ValueError(
                    "La registry et l'intégration des briques doivent partager "
                    "la même instance de SpecializedBrickRegistry."
                )
            self.brick_integration = brick_integration
        if brick_control is not None:
            if brick_control.integration is not self.brick_integration:
                raise ValueError(
                    "Le contrôle et l'orchestration des briques doivent partager "
                    "la même instance de SpecializedBrickIntegration."
                )
            self.brick_control = brick_control
        else:
            # The shared SecurityController is the default authority for bricks.
            # Keep the legacy registry injectable for existing isolated callers.
            authorization_source = (
                permission_registry
                if permission_registry is not None
                else self.security_controller
            )
            self.brick_control = SpecializedBrickControl(
                self.brick_integration, authorization_source
            )

    def register_specialized_brick(self, brick: "SpecializedBrick") -> None:
        """Register a specialized brick definition."""
        self.brick_registry.register(brick)

    def register_specialized_brick_adapter(
        self, adapter: "SpecializedBrickAdapter"
    ) -> None:
        """Bind an executable adapter to a registered specialized brick."""
        self.brick_integration.register_adapter(adapter)

    def can_execute_specialized_brick(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        autonomy_policy: "AutonomyPolicy | None" = None,
        *,
        subject_type: str = "principal",
    ) -> bool:
        """Return whether a specialized-brick operation may execute autonomously."""
        if self.brick_control is None:
            raise RuntimeError(
                "L'intégration des permissions est requise pour les briques spécialisées."
            )
        return self.brick_control.can_execute(
            subject_id, brick_id, capability_id, autonomy_policy,
            subject_type=subject_type,
        )

    def execute_specialized_brick(
        self,
        subject_id: str,
        brick_id: str,
        capability_id: str,
        payload: Any = None,
        autonomy_policy: "AutonomyPolicy | None" = None,
        *,
        subject_type: str = "principal",
    ) -> Any:
        """Authorize, control and execute a specialized-brick capability."""
        if self.brick_control is None:
            raise RuntimeError(
                "L'intégration des permissions est requise pour les briques spécialisées."
            )
        return self.brick_control.execute(
            subject_id,
            brick_id,
            capability_id,
            payload,
            autonomy_policy,
            subject_type=subject_type,
        )
