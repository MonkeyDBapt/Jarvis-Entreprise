import unittest

from jarvis.core import (
    Agent,
    AutonomyContext,
    AutonomyLevel,
    CompetenceEvidence,
    Permission,
    PermissionAssignment,
    PermissionAssignmentRegistry,
    RiskLevel,
)
from jarvis.orchestrator.maf_orchestrator import JarvisOrchestrator


class FakeRuntime:
    def chat(self, message, **kwargs):
        return "ok"


class OrchestratorAdaptiveAutonomyTests(unittest.TestCase):
    def setUp(self):
        permissions = PermissionAssignmentRegistry()
        permissions.register(
            PermissionAssignment(
                Permission("agent-1", "execute", "capability:search"),
                "agent:agent-1",
            )
        )
        self.orchestrator = JarvisOrchestrator(
            runtime=FakeRuntime(),
            permission_registry=permissions,
        )

    def test_low_risk_high_competence_reaches_bounded_autonomy(self):
        decision = self.orchestrator.evaluate_control(
            subject_id="agent-1",
            action="execute",
            resource="capability:search",
            scope="agent:agent-1",
            autonomy_evidence=CompetenceEvidence(
                "agent-1", "search", validated_runs=3, successful_runs=3,
                consecutive_successes=3,
            ),
            autonomy_context=AutonomyContext(risk=RiskLevel.LOW),
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.autonomy_policy.level, AutonomyLevel.BOUNDED)
        self.assertFalse(decision.requires_human_control)

    def test_high_risk_caps_even_delegated_competence(self):
        decision = self.orchestrator.evaluate_control(
            subject_id="agent-1",
            action="execute",
            resource="capability:search",
            scope="agent:agent-1",
            autonomy_evidence=CompetenceEvidence(
                "agent-1", "search", validated_runs=50, successful_runs=50,
                consecutive_successes=50,
            ),
            autonomy_context=AutonomyContext(risk=RiskLevel.HIGH),
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.autonomy_policy.level, AutonomyLevel.SUPERVISED)
        self.assertTrue(decision.requires_human_control)

    def test_missing_permission_remains_terminal(self):
        permissions = PermissionAssignmentRegistry()
        orchestrator = JarvisOrchestrator(
            runtime=FakeRuntime(),
            permission_registry=permissions,
        )
        decision = orchestrator.evaluate_control(
            subject_id="agent-1",
            action="execute",
            resource="capability:search",
            scope="agent:agent-1",
            autonomy_evidence=CompetenceEvidence(
                "agent-1", "search", validated_runs=50, successful_runs=50,
                consecutive_successes=50,
            ),
            autonomy_context=AutonomyContext(risk=RiskLevel.LOW),
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.autonomy_policy.level, AutonomyLevel.NONE)

    def test_explicit_human_approval_caps_autonomy(self):
        decision = self.orchestrator.evaluate_control(
            subject_id="agent-1",
            action="execute",
            resource="capability:search",
            scope="agent:agent-1",
            autonomy_evidence=CompetenceEvidence(
                "agent-1", "search", validated_runs=50, successful_runs=50,
                consecutive_successes=50,
            ),
            autonomy_context=AutonomyContext(
                risk=RiskLevel.LOW,
                require_human_approval=True,
            ),
        )
        self.assertEqual(decision.autonomy_policy.level, AutonomyLevel.SUPERVISED)
        self.assertTrue(decision.requires_human_control)


if __name__ == "__main__":
    unittest.main()
