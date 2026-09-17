from __future__ import annotations

import unittest

from jarvis.core import (
    AutonomyLevel,
    AutonomyPolicy,
    ControlOutcome,
    Permission,
    PermissionAssignment,
    PermissionAssignmentRegistry,
    SpecializedBrick,
    SpecializedBrickControl,
    SpecializedBrickIntegration,
    SpecializedBrickRegistry,
)


class FakeBrickAdapter:
    @property
    def brick_id(self) -> str:
        return "brick.demo"

    def supports(self, capability_id: str) -> bool:
        return capability_id == "demo.execute"

    def execute(self, capability_id: str, payload=None):
        return {"capability": capability_id, "payload": payload}


class SpecializedBrickControlTests(unittest.TestCase):
    def setUp(self) -> None:
        registry = SpecializedBrickRegistry()
        registry.register(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        integration = SpecializedBrickIntegration(registry)
        integration.register_adapter(FakeBrickAdapter())

        permissions = PermissionAssignmentRegistry()
        permissions.register(
            PermissionAssignment(
                Permission(
                    "agent-1",
                    "execute",
                    "brick:brick.demo:capability:demo.execute",
                ),
                "brick:brick.demo",
            )
        )
        self.control = SpecializedBrickControl(integration, permissions)

    def test_permission_and_autonomy_are_both_required(self) -> None:
        decision = self.control.evaluate(
            "agent-1",
            "brick.demo",
            "demo.execute",
            AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.outcome, ControlOutcome.AUTONOMOUS)

    def test_missing_permission_is_denied(self) -> None:
        decision = self.control.evaluate(
            "agent-2",
            "brick.demo",
            "demo.execute",
            AutonomyPolicy("agent-2", AutonomyLevel.BOUNDED),
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.outcome, ControlOutcome.DENIED)

    def test_missing_autonomy_requires_human_control(self) -> None:
        decision = self.control.evaluate(
            "agent-1", "brick.demo", "demo.execute"
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.outcome, ControlOutcome.APPROVAL_REQUIRED)
        self.assertFalse(self.control.can_execute("agent-1", "brick.demo", "demo.execute"))

    def test_supervised_autonomy_does_not_execute(self) -> None:
        decision = self.control.evaluate(
            "agent-1",
            "brick.demo",
            "demo.execute",
            AutonomyPolicy("agent-1", AutonomyLevel.SUPERVISED),
        )
        self.assertEqual(decision.outcome, ControlOutcome.SUPERVISED)
        with self.assertRaises(PermissionError):
            self.control.execute(
                "agent-1",
                "brick.demo",
                "demo.execute",
                autonomy_policy=AutonomyPolicy("agent-1", AutonomyLevel.SUPERVISED),
            )

    def test_autonomous_execution_is_allowed(self) -> None:
        result = self.control.execute(
            "agent-1",
            "brick.demo",
            "demo.execute",
            {"value": 1},
            AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
        )
        self.assertEqual(result, {"capability": "demo.execute", "payload": {"value": 1}})


if __name__ == "__main__":
    unittest.main()
