from __future__ import annotations

import unittest

from jarvis.core import SecurityController, SecurityRule


class FailingAuditRecorder:
    def record(self, event):
        raise OSError("audit database unavailable")


class SecurityAuditFailClosedTests(unittest.TestCase):
    def test_authorized_operation_is_blocked_when_security_audit_fails(self):
        controller = SecurityController(
            rules={SecurityRule("owner", "execute", "capability:test")},
            audit_recorder=FailingAuditRecorder(),
        )

        with self.assertRaisesRegex(OSError, "audit database unavailable"):
            controller.authorize("owner", "execute", "capability:test")

    def test_denied_operation_remains_denied_when_security_audit_fails(self):
        controller = SecurityController(audit_recorder=FailingAuditRecorder())

        with self.assertRaisesRegex(OSError, "audit database unavailable"):
            controller.authorize("guest", "execute", "capability:test")

        self.assertFalse(controller.is_allowed("guest", "execute", "capability:test"))


if __name__ == "__main__":
    unittest.main()
