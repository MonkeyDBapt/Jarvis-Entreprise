import unittest

from jarvis.evolution import (
    EvolutionImpact,
    EvolutionNeed,
    EvolutionNeedSource,
    EvolutionPlanner,
    EvolutionPlanningInput,
    EvolutionRisk,
    EvolutionRiskLevel,
    EvolutionTarget,
)


class EvolutionPlanningTests(unittest.TestCase):
    def make_need(self):
        return EvolutionNeed(
            id="need-1",
            title="Improve resilience reporting",
            source=EvolutionNeedSource.OBSERVABILITY,
            target=EvolutionTarget.RESILIENCE,
            rationale="Repeated operational signals justify reviewing resilience reporting.",
            evidence=("metric: recovery_failures",),
        )

    def make_input(self):
        return EvolutionPlanningInput(
            objective="Make resilience recovery outcomes easier to verify.",
            analysis="The change is limited to resilience reporting contracts and tests.",
            impact=EvolutionImpact(
                summary="No runtime mutation is performed during planning.",
                affected_domains=("resilience", "verification"),
                compatibility_constraints=("preserve existing resilience semantics",),
            ),
            dependencies=("existing resilience contracts", "verification layer"),
            changes=("add explicit recovery outcome reporting",),
            risks=(
                EvolutionRisk(
                    description="Reporting could diverge from existing semantics.",
                    level=EvolutionRiskLevel.MEDIUM,
                    mitigation="Validate against existing resilience tests before acceptance.",
                ),
            ),
            validation_steps=("run the complete unittest suite", "run GitHub Actions CI"),
            rollback_strategy="Revert the isolated planning change before any application step.",
        )

    def test_planner_preserves_need_and_records_plan(self):
        plan = EvolutionPlanner().plan(self.make_need(), self.make_input(), plan_id="plan-1")

        self.assertEqual(plan.id, "plan-1")
        self.assertEqual(plan.need_id, "need-1")
        self.assertEqual(plan.title, "Improve resilience reporting")
        self.assertEqual(plan.impact.affected_domains, ("resilience", "verification"))
        self.assertEqual(plan.dependencies[0], "existing resilience contracts")
        self.assertEqual(plan.risks[0].level, EvolutionRiskLevel.MEDIUM)
        self.assertEqual(len(plan.validation_steps), 2)

    def test_planning_is_inert(self):
        need = self.make_need()
        plan = EvolutionPlanner().plan(need, self.make_input(), plan_id="plan-2")

        self.assertEqual(need.id, "need-1")
        self.assertEqual(plan.need_id, need.id)
        self.assertFalse(hasattr(plan, "apply"))
        self.assertFalse(hasattr(plan, "execute"))

    def test_plan_requires_changes_validation_and_rollback(self):
        base = self.make_input()
        with self.assertRaises(ValueError):
            EvolutionPlanner().plan(
                self.make_need(),
                EvolutionPlanningInput(
                    objective=base.objective,
                    analysis=base.analysis,
                    impact=base.impact,
                    validation_steps=base.validation_steps,
                    rollback_strategy=base.rollback_strategy,
                ),
                plan_id="plan-3",
            )


if __name__ == "__main__":
    unittest.main()
