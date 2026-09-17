import unittest

from jarvis.core import (
    Agent,
    AgentRegistry,
    AutonomyEvaluator,
    AutonomyLevel,
    AutonomyPolicy,
    AuthorizationEvaluator,
    AuthorizationRequest,
    Capability,
    CapabilityAssignmentManager,
    CapabilityExecutor,
    CapabilityRegistry,
    Permission,
    PermissionAssignment,
    PermissionAssignmentRegistry,
    SecurityController,
    SecurityControlledExecutor,
)


class PermissionsAutonomySecuritySystemTests(unittest.TestCase):
    def setUp(self):
        self.agent_registry = AgentRegistry()
        self.capability_registry = CapabilityRegistry()
        self.assignment = CapabilityAssignmentManager(
            self.agent_registry, self.capability_registry
        )
        self.executor = CapabilityExecutor(
            self.agent_registry, self.capability_registry, self.assignment
        )
        self.agent_registry.register(Agent("agent-1", "Test agent"))
        self.capability_registry.register(
            Capability("search", "Search", "System test capability")
        )
        self.assignment.assign("agent-1", "search")
        self.executor.register_handler("search", lambda payload: {"result": payload})

        self.security = SecurityController()
        self.controlled_executor = SecurityControlledExecutor(
            self.executor, self.security
        )

    def test_permission_autonomy_and_security_allow_authorized_bounded_execution(self):
        permission_registry = PermissionAssignmentRegistry()
        permission_registry.register(
            PermissionAssignment(
                Permission("agent-1", "execute", "capability:search"),
                "agent:agent-1",
            )
        )
        authorization = AuthorizationEvaluator(permission_registry)
        decision = authorization.evaluate(
            AuthorizationRequest(
                "agent-1", "execute", "capability:search", "agent:agent-1"
            )
        )
        self.assertTrue(decision.allowed)

        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)
        self.assertTrue(AutonomyEvaluator.can_act_without_approval(policy))

        self.security.allow("agent-1", "execute", "capability:search")
        self.assertTrue(self.controlled_executor.can_execute("agent-1", "agent-1", "search"))
        self.assertEqual(
            self.controlled_executor.execute(
                "agent-1", "agent-1", "search", {"query": "jarvis"}
            ),
            {"result": {"query": "jarvis"}},
        )

    def test_missing_permission_denies_even_when_autonomy_is_bounded(self):
        policy = AutonomyPolicy("agent-1", AutonomyLevel.BOUNDED)
        self.assertTrue(AutonomyEvaluator.can_act_without_approval(policy))
        self.assertFalse(self.controlled_executor.can_execute("agent-1", "agent-1", "search"))
        with self.assertRaises(PermissionError):
            self.controlled_executor.execute("agent-1", "agent-1", "search", None)

    def test_supervised_agent_requires_approval_even_with_security_permission(self):
        self.security.allow("agent-1", "execute", "capability:search")
        policy = AutonomyPolicy("agent-1", AutonomyLevel.SUPERVISED)
        self.assertTrue(AutonomyEvaluator.requires_approval(policy))
        self.assertFalse(AutonomyEvaluator.can_act_without_approval(policy))
        self.assertTrue(self.controlled_executor.can_execute("agent-1", "agent-1", "search"))

    def test_revocation_blocks_execution(self):
        self.security.allow("agent-1", "execute", "capability:search")
        self.assertTrue(self.controlled_executor.can_execute("agent-1", "agent-1", "search"))
        self.security.revoke("agent-1", "execute", "capability:search")
        self.assertFalse(self.controlled_executor.can_execute("agent-1", "agent-1", "search"))
        with self.assertRaises(PermissionError):
            self.controlled_executor.execute("agent-1", "agent-1", "search", None)


if __name__ == "__main__":
    unittest.main()
