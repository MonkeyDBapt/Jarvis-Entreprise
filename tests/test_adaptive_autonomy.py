import unittest

from jarvis.core.adaptive_autonomy import (
    AdaptiveAutonomyEvaluator,
    AutonomyContext,
    AutonomyThresholds,
    CompetenceEvidence,
    RiskLevel,
)
from jarvis.core.autonomy import AutonomyLevel
from jarvis.core.authorization import AuthorizationDecision, AuthorizationRequest
from jarvis.core.permission import Permission
from jarvis.core.control import ControlEvaluator, ControlOutcome


def authorization(allowed: bool = True) -> AuthorizationDecision:
    request = AuthorizationRequest(
        "agent-1", "execute", "capability:search", "agent:agent-1"
    )
    return AuthorizationDecision(
        allowed=allowed,
        request=request,
        matched_permission=Permission("agent-1", "execute", "capability:search")
        if allowed else None,
    )


class AdaptiveAutonomyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = AdaptiveAutonomyEvaluator(
            AutonomyThresholds(
                supervised_validations=1,
                bounded_validations=3,
                bounded_success_rate=0.80,
                delegated_validations=5,
                delegated_success_rate=0.90,
                delegated_consecutive_successes=5,
            )
        )
        self.context = AutonomyContext()

    def test_progresses_from_assisted_to_bounded_and_delegated(self) -> None:
        assisted = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search"),
            self.context,
        )
        self.assertEqual(assisted.policy.level, AutonomyLevel.ASSISTED)

        bounded = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search", 3, 3, 0, 3),
            self.context,
        )
        self.assertEqual(bounded.policy.level, AutonomyLevel.BOUNDED)

        delegated = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search", 5, 5, 0, 5),
            self.context,
        )
        self.assertEqual(delegated.policy.level, AutonomyLevel.DELEGATED)

    def test_failure_and_risk_reduce_autonomy(self) -> None:
        result = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search", 5, 4, 1, 2),
            AutonomyContext(risk=RiskLevel.HIGH),
        )
        self.assertEqual(result.policy.level, AutonomyLevel.SUPERVISED)

    def test_sensitive_or_irreversible_context_never_allows_full_autonomy(self) -> None:
        evidence = CompetenceEvidence("agent-1", "search", 5, 5, 0, 5)
        sensitive = self.evaluator.evaluate(
            authorization(), evidence, AutonomyContext(sensitive=True)
        )
        irreversible = self.evaluator.evaluate(
            authorization(), evidence, AutonomyContext(reversible=False)
        )
        self.assertEqual(sensitive.policy.level, AutonomyLevel.SUPERVISED)
        self.assertEqual(irreversible.policy.level, AutonomyLevel.SUPERVISED)

    def test_permission_denial_is_terminal(self) -> None:
        result = self.evaluator.evaluate(
            authorization(False),
            CompetenceEvidence("agent-1", "search", 50, 50, 0, 50),
            self.context,
        )
        self.assertEqual(result.policy.level, AutonomyLevel.NONE)
        self.assertFalse(result.authorized)

    def test_control_gate_consumes_adaptive_policy(self) -> None:
        result = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search", 3, 3, 0, 3),
            self.context,
        )
        decision = ControlEvaluator.evaluate_adaptive(
            authorization(),
            CompetenceEvidence("agent-1", "search", 3, 3, 0, 3),
            self.context,
            thresholds=self.evaluator.thresholds,
        )
        self.assertEqual(result.policy.level, AutonomyLevel.BOUNDED)
        self.assertEqual(decision.outcome, ControlOutcome.AUTONOMOUS)

    def test_explicit_human_approval_survives_high_competence(self) -> None:
        decision = ControlEvaluator.evaluate_adaptive(
            authorization(),
            CompetenceEvidence("agent-1", "search", 50, 50, 0, 50),
            AutonomyContext(require_human_approval=True),
            thresholds=self.evaluator.thresholds,
        )
        self.assertEqual(decision.outcome, ControlOutcome.SUPERVISED)
        self.assertTrue(decision.requires_human_control)

    def test_configured_maximum_caps_autonomy(self) -> None:
        result = self.evaluator.evaluate(
            authorization(),
            CompetenceEvidence("agent-1", "search", 50, 50, 0, 50),
            self.context,
            configured_max_level=AutonomyLevel.BOUNDED,
        )
        self.assertEqual(result.policy.level, AutonomyLevel.BOUNDED)


if __name__ == "__main__":
    unittest.main()
