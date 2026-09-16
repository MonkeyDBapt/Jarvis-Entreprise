import unittest

from jarvis.evolution import (
    EvolutionDecision,
    EvolutionImpact,
    EvolutionNeed,
    EvolutionNeedSource,
    EvolutionPlan,
    EvolutionRisk,
    EvolutionRiskLevel,
    EvolutionStrategyEvaluator,
    EvolutionTarget,
)


class EvolutionStrategyTests(unittest.TestCase):
    def make_plan(self, level=EvolutionRiskLevel.LOW):
        return EvolutionPlan(
            id="plan-1",
            need_id="need-1",
            title="Improve resilience reporting",
            objective="Improve verification of recovery outcomes.",
            analysis="The change remains bounded to reporting contracts.",
            impact=EvolutionImpact(
                summary="No mutation occurs during decision evaluation.",
                affected_domains=("resilience", "verification"),
            ),
            changes=("add explicit recovery outcome reporting",),
            risks=(
                EvolutionRisk(
                    description="Risk level for decision evaluation.",
                    level=level,
                    mitigation="Run the declared validations before application.",
                ),
            ),
            validation_steps=("run the complete unittest suite",),
            rollback_strategy="Revert the isolated change before application.",
        )

    def test_low_risk_can_proceed_to_next_governed_step(self):
        record = EvolutionStrategyEvaluator().decide(self.make_plan(), decision_id="decision-1")
        self.assertEqual(record.decision, EvolutionDecision.PROCEED)
        self.assertEqual(record.plan_id, "plan-1")
        self.assertEqual(record.affected_domains, ("resilience", "verification"))

    def test_medium_risk_is_deferred(self):
        record = EvolutionStrategyEvaluator().decide(
            self.make_plan(EvolutionRiskLevel.MEDIUM), decision_id="decision-2"
        )
        self.assertEqual(record.decision, EvolutionDecision.DEFER)

    def test_high_and_critical_risk_require_review(self):
        for level in (EvolutionRiskLevel.HIGH, EvolutionRiskLevel.CRITICAL):
            with self.subTest(level=level):
                record = EvolutionStrategyEvaluator().decide(
                    self.make_plan(level), decision_id=f"decision-{level.value}"
                )
                self.assertEqual(record.decision, EvolutionDecision.REVIEW_REQUIRED)
                self.assertEqual(record.strategy.required_approvals, ("evolution-governance",))

    def test_decision_is_inert(self):
        record = EvolutionStrategyEvaluator().decide(self.make_plan(), decision_id="decision-3")
        self.assertFalse(hasattr(record, "apply"))
        self.assertFalse(hasattr(record, "execute"))


if __name__ == "__main__":
    unittest.main()
