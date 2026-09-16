import unittest

from jarvis.evolution import (
    EvolutionDecision,
    EvolutionExecutionStatus,
    EvolutionExecutor,
    EvolutionImpact,
    EvolutionPlan,
    EvolutionRisk,
    EvolutionRiskLevel,
    EvolutionStrategy,
    EvolutionDecisionRecord,
)


class EvolutionExecutionTests(unittest.TestCase):
    def make_record(self, decision=EvolutionDecision.PROCEED):
        plan = EvolutionPlan(
            id="plan-1",
            need_id="need-1",
            title="Controlled evolution",
            objective="Apply a bounded evolution.",
            analysis="The change is explicitly planned and validated.",
            impact=EvolutionImpact(summary="Bounded test impact.", affected_domains=("evolution",)),
            changes=("apply controlled change",),
            risks=(EvolutionRisk("Test risk", EvolutionRiskLevel.LOW, "Use validation gates."),),
            validation_steps=("validation-1",),
            rollback_strategy="Revert the isolated change.",
        )
        strategy = EvolutionStrategy(
            decision=decision,
            rationale="Explicit test decision.",
            required_approvals=("evolution-governance",) if decision is EvolutionDecision.REVIEW_REQUIRED else (),
            required_validations=plan.validation_steps,
            rollback_strategy=plan.rollback_strategy,
        )
        return EvolutionDecisionRecord(
            id="decision-1",
            plan_id=plan.id,
            decision=decision,
            strategy=strategy,
            affected_domains=plan.impact.affected_domains,
        )

    def test_proceed_executes_only_after_control_and_validations_pass(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="execution-1",
            control_check=lambda: True,
            validations=(lambda: True, lambda: True),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.EXECUTED)
        self.assertTrue(result.applied)
        self.assertEqual(calls, ["applied"])

    def test_denied_control_blocks_application(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="execution-control-denied",
            control_check=lambda: False,
            validations=(lambda: True,),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
        self.assertFalse(result.applied)
        self.assertEqual(calls, [])

    def test_failed_validation_blocks_application(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="execution-2",
            control_check=lambda: True,
            validations=(lambda: True, lambda: False),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.FAILED_VALIDATION)
        self.assertFalse(result.applied)
        self.assertEqual(calls, [])

    def test_non_proceed_decisions_never_apply(self):
        for decision in (EvolutionDecision.DEFER, EvolutionDecision.REVIEW_REQUIRED, EvolutionDecision.REJECT):
            with self.subTest(decision=decision):
                calls = []
                result = EvolutionExecutor().execute(
                    self.make_record(decision),
                    execution_id=f"execution-{decision.value}",
                    control_check=lambda: True,
                    validations=(lambda: True,),
                    apply=lambda: calls.append("applied"),
                )
                self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
                self.assertFalse(result.applied)
                self.assertEqual(calls, [])

    def test_empty_validation_set_blocks_application(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="execution-4",
            control_check=lambda: True,
            validations=(),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.FAILED_VALIDATION)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
