import unittest

from jarvis.evolution import (
    EvolutionApproval,
    EvolutionApprovalStatus,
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


class EvolutionApprovalTests(unittest.TestCase):
    def make_record(self):
        plan = EvolutionPlan(
            id="plan-review",
            need_id="need-1",
            title="Reviewed evolution",
            objective="Apply a bounded reviewed evolution.",
            analysis="High-risk change requiring explicit governance.",
            impact=EvolutionImpact(summary="Controlled impact.", affected_domains=("evolution",)),
            changes=("apply reviewed change",),
            risks=(EvolutionRisk("High risk", EvolutionRiskLevel.HIGH, "Human review."),),
            validation_steps=("validation-1",),
            rollback_strategy="Restore the previous version.",
        )
        strategy = EvolutionStrategy(
            decision=EvolutionDecision.REVIEW_REQUIRED,
            rationale="Human review required.",
            required_approvals=("evolution-governance",),
            required_validations=plan.validation_steps,
            rollback_strategy=plan.rollback_strategy,
        )
        return EvolutionDecisionRecord(
            id="decision-review",
            plan_id=plan.id,
            decision=EvolutionDecision.REVIEW_REQUIRED,
            strategy=strategy,
            affected_domains=plan.impact.affected_domains,
        )

    def test_review_required_is_blocked_without_approval(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="exec-no-approval",
            control_check=lambda: True,
            validations=(lambda: True,),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
        self.assertEqual(calls, [])

    def test_review_required_requires_matching_explicit_approval(self):
        calls = []
        result = EvolutionExecutor().execute(
            self.make_record(),
            execution_id="exec-approved",
            control_check=lambda: True,
            validations=(lambda: True,),
            approval=EvolutionApproval(
                approval_id="approval-1",
                plan_id="plan-review",
                approver_id="human-1",
                status=EvolutionApprovalStatus.APPROVED,
                rationale="Approved after review.",
            ),
            apply=lambda: calls.append("applied"),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.EXECUTED)
        self.assertEqual(calls, ["applied"])

    def test_wrong_or_rejected_approval_does_not_apply(self):
        for approval in (
            EvolutionApproval(
                approval_id="approval-wrong",
                plan_id="other-plan",
                approver_id="human-1",
                status=EvolutionApprovalStatus.APPROVED,
                rationale="Wrong plan.",
            ),
            EvolutionApproval(
                approval_id="approval-rejected",
                plan_id="plan-review",
                approver_id="human-1",
                status=EvolutionApprovalStatus.REJECTED,
                rationale="Rejected after review.",
            ),
        ):
            with self.subTest(approval=approval.approval_id):
                calls = []
                result = EvolutionExecutor().execute(
                    self.make_record(),
                    execution_id=f"exec-{approval.approval_id}",
                    control_check=lambda: True,
                    validations=(lambda: True,),
                    approval=approval,
                    apply=lambda: calls.append("applied"),
                )
                self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
