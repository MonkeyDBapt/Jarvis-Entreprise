"""Security boundary for external JARVIS interfaces."""

from __future__ import annotations

from dataclasses import dataclass

from jarvis.core.security import SecurityController


@dataclass(frozen=True)
class InterfaceSecurityContext:
    """Trusted caller context supplied by an authenticated transport boundary."""

    subject_id: str
    authenticated: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.subject_id, str) or not self.subject_id.strip():
            raise ValueError("subject_id must be a non-empty string")


class InterfaceSecurityGuard:
    """Fail-closed authorization guard for interface entry points."""

    def __init__(self, controller: SecurityController, *, interface_id: str) -> None:
        if not isinstance(controller, SecurityController):
            raise TypeError("controller must be a SecurityController")
        if not isinstance(interface_id, str) or not interface_id.strip():
            raise ValueError("interface_id must be a non-empty string")
        self._controller = controller
        self.interface_id = interface_id

    def authorize(self, context: InterfaceSecurityContext) -> None:
        """Require an authenticated caller with explicit access to this interface."""
        if not isinstance(context, InterfaceSecurityContext):
            raise TypeError("context must be an InterfaceSecurityContext")
        if not context.authenticated:
            raise PermissionError("Accès refusé : le sujet n'est pas authentifié.")
        self._controller.authorize(
            context.subject_id,
            "access",
            f"interface:{self.interface_id}",
        )

    def is_allowed(self, context: InterfaceSecurityContext) -> bool:
        """Return whether the caller is authenticated and explicitly authorized."""
        if not isinstance(context, InterfaceSecurityContext):
            raise TypeError("context must be an InterfaceSecurityContext")
        return context.authenticated and self._controller.is_allowed(
            context.subject_id,
            "access",
            f"interface:{self.interface_id}",
        )


__all__ = ["InterfaceSecurityContext", "InterfaceSecurityGuard"]
