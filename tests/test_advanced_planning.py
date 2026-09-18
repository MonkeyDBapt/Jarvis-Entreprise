import unittest

from jarvis.agents import AgentCoordinator, AgentTask
from jarvis.core import Agent, AgentAssignmentManager, AgentLifecycleManager, AgentRegistry, Organization
from jarvis.orchestrator.planning import ExecutionPlan, PlanStep, ResourceResolver, RuntimePlanner
from jarvis.orchestrator.verification import OrchestrationVerifier


class FakeRuntime:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def chat(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.response


class AdvancedPlanningTests(unittest.TestCase):
    def test_multi_step_dependencies_are_topologically_ordered(self):
        plan = ExecutionPlan(
            "goal",
            "analysis",
            (
                PlanStep("final", "final", "final", depends_on=("prepare",)),
                PlanStep("prepare", "prepare", "prepare"),
                PlanStep("independent", "independent", "independent"),
            ),
        )
        self.assertEqual(
            [step.id for step in plan.execution_order()],
            ["prepare", "independent", "final"],
        )

    def test_unknown_dependency_is_rejected(self):
        with self.assertRaises(ValueError):
            ExecutionPlan(
                "goal",
                "analysis",
                (PlanStep("a", "a", "a", depends_on=("missing",)),),
            )

    def test_dependency_cycle_is_rejected(self):
        with self.assertRaises(ValueError):
            ExecutionPlan(
                "goal",
                "analysis",
                (
                    PlanStep("a", "a", "a", depends_on=("b",)),
                    PlanStep("b", "b", "b", depends_on=("a",)),
                ),
            )

    def test_resource_resolution_keeps_dependency_metadata(self):
        registry = AgentRegistry()
        organization = Organization(id="org", name="org")
        assignment = AgentAssignmentManager(registry, organization)
        lifecycle = AgentLifecycleManager(registry)
        agent = Agent(id="agent-a", name="A", role="worker", capabilities=("build",))
        registry.register(agent)
        lifecycle.register(agent.id)
        lifecycle.activate(agent.id)
        resolver = ResourceResolver(AgentCoordinator(assignment, lifecycle))
        plan = ExecutionPlan(
            "goal",
            "analysis",
            (PlanStep("a", "a", "a", required_capabilities=("build",)),),
        )
        resolved = resolver.resolve(plan)
        self.assertEqual(resolved[0].agent_id, "agent-a")

    def test_verification_fails_when_expected_fragment_is_missing(self):
        report = OrchestrationVerifier().verify("step-1", "wrong", ("expected",))
        self.assertFalse(report.passed)

    def test_runtime_planner_can_revise_after_failure(self):
        payload = '{"analysis":"revised","strategy":"revision","steps":[{"id":"retry","objective":"retry","prompt":"retry","verification_contains":["ok"],"depends_on":[]}]}'
        runtime = FakeRuntime(payload)
        planner = RuntimePlanner(runtime)
        original = ExecutionPlan("goal", "analysis", (PlanStep("failed", "failed", "failed"),))
        revised = planner.revise(
            original,
            failed_step="failed",
            failure="missing expected fragment",
            completed_results=(),
        )
        self.assertEqual(revised.steps[0].id, "retry")
        self.assertIn("failed", runtime.prompts[0])


if __name__ == "__main__":
    unittest.main()
