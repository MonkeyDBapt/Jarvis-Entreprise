"""Security and control boundary checks for Phase 12.7."""

from __future__ import annotations

import unittest

from jarvis.core.security import SecurityController
from jarvis.interfaces.security import InterfaceSecurityContext, InterfaceSecurityGuard


class InterfaceSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = SecurityController()
        self.guard = InterfaceSecurityGuard(self.controller, interface_id="api")

    def test_explicit_access_is_allowed(self) -> None:
        self.controller.allow("user-1", "access", "interface:api")
        context = InterfaceSecurityContext("user-1", authenticated=True)

        self.assertTrue(self.guard.is_allowed(context))
        self.guard.authorize(context)

    def test_missing_access_is_denied(self) -> None:
        context = InterfaceSecurityContext("user-1", authenticated=True)

        self.assertFalse(self.guard.is_allowed(context))
        with self.assertRaises(PermissionError):
            self.guard.authorize(context)

    def test_unauthenticated_context_is_denied(self) -> None:
        self.controller.allow("user-1", "access", "interface:api")
        context = InterfaceSecurityContext("user-1", authenticated=False)

        self.assertFalse(self.guard.is_allowed(context))
        with self.assertRaises(PermissionError):
            self.guard.authorize(context)

    def test_access_is_scoped_to_interface(self) -> None:
        self.controller.allow("user-1", "access", "interface:cli")
        context = InterfaceSecurityContext("user-1", authenticated=True)

        self.assertFalse(self.guard.is_allowed(context))
        with self.assertRaises(PermissionError):
            self.guard.authorize(context)

    def test_revocation_blocks_access(self) -> None:
        self.controller.allow("user-1", "access", "interface:api")
        context = InterfaceSecurityContext("user-1", authenticated=True)
        self.controller.revoke("user-1", "access", "interface:api")

        self.assertFalse(self.guard.is_allowed(context))


if __name__ == "__main__":
    unittest.main()
