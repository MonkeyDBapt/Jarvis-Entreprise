import unittest

from jarvis.evolution import (
    EvolutionDecision,
    EvolutionDecisionRecord,
    EvolutionExecutor,
    EvolutionExecutionStatus,
    EvolutionImpact,
    EvolutionPlan,
    EvolutionRisk,
    EvolutionRiskLevel,
    EvolutionStrategy,
    EvolutionVersion,
    VersionRegistry,
    VersionStatus,
)


def make_record(*, decision=EvolutionDecision.PROCEED, validations=("unit",)) -> EvolutionDecisionRecord:
    strategy = EvolutionStrategy(
        decision=decision,
        rationale="controlled test",
        required_approvals=("evolution-governance",) if decision is EvolutionDecision.REVIEW_REQUIRED else (),
        required_validations=validations,
        rollback_strategy="restore previous version",
    )
    return EvolutionDecisionRecord(
        id="decision-1",
        plan_id="plan-1",
        decision=decision,
        strategy=strategy,
    )


class EvolutionSafetyTests(unittest.TestCase):
    def test_execution_requires_exactly_all_declared_validations(self) -> None:
        applied = []
        result = EvolutionExecutor().execute(
            make_record(validations=("unit", "integration")),
            execution_id="exec-1",
            control_check=lambda: True,
            validations=(lambda: True,),
            apply=lambda: applied.append(True),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.FAILED_VALIDATION)
        self.assertFalse(result.applied)
        self.assertEqual(applied, [])

    def test_review_required_without_matching_approval_is_blocked(self) -> None:
        applied = []
        result = EvolutionExecutor().execute(
            make_record(decision=EvolutionDecision.REVIEW_REQUIRED),
            execution_id="exec-2",
            control_check=lambda: True,
            validations=(lambda: True,),
            apply=lambda: applied.append(True),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
        self.assertFalse(result.applied)
        self.assertEqual(applied, [])

    def test_control_denial_prevents_application(self) -> None:
        applied = []
        result = EvolutionExecutor().execute(
            make_record(),
            execution_id="exec-3",
            control_check=lambda: False,
            validations=(lambda: True,),
            apply=lambda: applied.append(True),
        )
        self.assertEqual(result.status, EvolutionExecutionStatus.BLOCKED)
        self.assertFalse(result.applied)
        self.assertEqual(applied, [])


class EvolutionRollbackTests(unittest.TestCase):
    def test_unknown_or_unauthorized_rollback_is_inert(self) -> None:
        registry = VersionRegistry()
        registry.register(EvolutionVersion(id="v1", revision="r1", state_fingerprint="fp1"))
        registry.register(
            EvolutionVersion(
                id="v2",
                parent_id="v1",
                revision="r2",
                state_fingerprint="fp2",
            )
        )

        unknown = registry.rollback(
            "missing",
            rollback_id="rb-1",
            control_check=lambda: True,
            validation_check=lambda _: True,
            restore=lambda _: None,
        )
        self.assertEqual(unknown.status.value, "unknown_version")
        self.assertEqual(registry.current.id, "v1")

        denied = registry.rollback(
            "v2",
            rollback_id="rb-2",
            control_check=lambda: False,
            validation_check=lambda _: True,
            restore=lambda _: None,
        )
        self.assertEqual(denied.status.value, "blocked")
        self.assertEqual(registry.current.id, "v1")

    def test_explicit_rollback_requires_validation_and_restores_known_state(self) -> None:
        registry = VersionRegistry()
        registry.register(EvolutionVersion(id="v1", revision="r1", state_fingerprint="fp1"))
        registry.register(
            EvolutionVersion(
                id="v2",
                parent_id="v1",
                revision="r2",
                state_fingerprint="fp2",
            )
        )
        self.assertTrue(
            registry.promote(
                "v2",
                control_check=lambda: True,
                validation_check=lambda version: version.state_fingerprint == "fp2",
            )
        )
        self.assertEqual(registry.current.id, "v2")

        restored = []
        result = registry.rollback(
            "v1",
            rollback_id="rb-3",
            control_check=lambda: True,
            validation_check=lambda version: version.state_fingerprint == "fp1",
            restore=lambda version: restored.append(version.id),
        )
        self.assertEqual(result.status.value, "rolled_back")
        self.assertTrue(result.applied)
        self.assertEqual(restored, ["v1"])
        self.assertEqual(registry.current.id, "v1")


if __name__ == "__main__":
    unittest.main()
