from __future__ import annotations

import unittest

from jarvis.core import (
    AutonomyLevel,
    AutonomyPolicy,
    Permission,
    PermissionAssignment,
    PermissionAssignmentRegistry,
    SpecializedBrick,
)
from jarvis.orchestrator.specialized_brick_orchestrator import SpecializedBrickOrchestrator


class FakeBrickAdapter:
    @property
    def brick_id(self) -> str:
        return "brick.demo"

    def supports(self, capability_id: str) -> bool:
        return capability_id == "demo.execute"

    def execute(self, capability_id: str, payload=None):
        return {"capability": capability_id, "payload": payload}


class SpecializedBrickOrchestratorTests(unittest.TestCase):
    def setUp(self) -> None:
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
        self.orchestrator = SpecializedBrickOrchestrator(
            permission_registry=permissions
        )
        self.orchestrator.register_specialized_brick(
            SpecializedBrick(
                id="brick.demo",
                name="Demo Brick",
                family="demo",
                capabilities=["demo.execute"],
            )
        )
        self.orchestrator.register_specialized_brick_adapter(FakeBrickAdapter())

    def test_brick_is_registered_and_executable_through_orchestrator(self) -> None:
        self.assertTrue(
            self.orchestrator.can_execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
                AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
            )
        )
        result = self.orchestrator.execute_specialized_brick(
            "agent-1",
            "brick.demo",
            "demo.execute",
            {"value": 1},
            AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED),
        )
        self.assertEqual(
            result,
            {"capability": "demo.execute", "payload": {"value": 1}},
        )

    def test_permission_control_is_enforced_at_orchestrator_boundary(self) -> None:
        with self.assertRaises(PermissionError):
            self.orchestrator.execute_specialized_brick(
                "agent-2",
                "brick.demo",
                "demo.execute",
                autonomy_policy=AutonomyPolicy("agent-2", AutonomyLevel.BOUNDED),
            )

    def test_human_control_is_not_bypassed(self) -> None:
        with self.assertRaises(PermissionError):
            self.orchestrator.execute_specialized_brick(
                "agent-1",
                "brick.demo",
                "demo.execute",
            )

    def test_missing_permission_configuration_blocks_brick_execution(self) -> None:
        orchestrator = SpecializedBrickOrchestrator()
        with self.assertRaises(RuntimeError):
            orchestrator.can_execute_specialized_brick(
                "agent-1", "brick.demo", "demo.execute"
            )


if __name__ == "__main__":
    unittest.main()
