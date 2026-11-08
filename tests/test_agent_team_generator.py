from __future__ import annotations

import unittest
from dataclasses import replace

from jarvis.agents import AgentTeamConflictError, AgentTeamGenerator
from jarvis.core import Agent, AgentLifecycleManager, AgentRegistry
from jarvis.orchestrator.planning import ExecutionPlan, PlanStep


class AgentTeamGeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = AgentRegistry()
        self.lifecycle = AgentLifecycleManager(self.registry)
        self.generator = AgentTeamGenerator(self.registry, self.lifecycle)

    def add_agent(self, agent_id: str, capabilities: list[str], role: str = "worker") -> Agent:
        agent = Agent(
            id=agent_id,
            name=agent_id.title(),
            role=role,
            capabilities=capabilities,
        )
        self.registry.register(agent)
        self.lifecycle.register(agent_id)
        self.lifecycle.activate(agent_id)
        return agent

    @staticmethod
    def plan(*steps: PlanStep) -> ExecutionPlan:
        return ExecutionPlan("mission objective", "analysis", tuple(steps))

    @staticmethod
    def resolved(*steps: PlanStep) -> dict[str, PlanStep]:
        return {step.id: step for step in steps}

    def test_simple_mission_composes_a_single_agent_team(self) -> None:
        self.add_agent("general", ["response"])
        step = PlanStep("answer", "Answer the question", "Answer", ("response",))
        plan = self.plan(step)

        team = self.generator.generate(plan, self.resolved(replace(step, agent_id="general")))

        self.assertEqual(team.agent_ids, ("general",))
        self.assertEqual(team.members[0].step_ids, ("answer",))
        self.assertEqual(team.assignments[0].agent_id, "general")

    def test_complex_mission_composes_distinct_agents_and_preserves_dependencies(self) -> None:
        self.add_agent("researcher", ["research"])
        self.add_agent("writer", ["writing"])
        research = PlanStep("research", "Collect facts", "Research", ("research",), role="research")
        writing = PlanStep(
            "write", "Write the synthesis", "Write", ("writing",),
            role="writing", depends_on=("research",),
        )
        plan = self.plan(writing, research)

        team = self.generator.generate(
            plan,
            self.resolved(
                replace(research, agent_id="researcher"),
                replace(writing, agent_id="writer"),
            ),
        )

        self.assertEqual(set(team.agent_ids), {"researcher", "writer"})
        assignment = {item.step_id: item for item in team.assignments}
        self.assertEqual(assignment["write"].depends_on, ("research",))
        self.assertEqual(assignment["write"].role, "writing")

    def test_repeated_agent_is_deduplicated_into_one_team_member(self) -> None:
        self.add_agent("generalist", ["research", "writing"])
        first = PlanStep("research", "Research", "Research", ("research",), role="research")
        second = PlanStep("write", "Write", "Write", ("writing",), role="writing")
        plan = self.plan(first, second)

        team = self.generator.generate(
            plan,
            self.resolved(
                replace(first, agent_id="generalist"),
                replace(second, agent_id="generalist"),
            ),
        )

        self.assertEqual(team.agent_ids, ("generalist",))
        self.assertEqual(team.members[0].step_ids, ("research", "write"))
        self.assertEqual(team.members[0].roles, ("research", "writing"))

    def test_unavailable_agent_is_rejected(self) -> None:
        self.add_agent("offline", ["research"])
        self.lifecycle.deactivate("offline")
        step = PlanStep("research", "Research", "Research", ("research",))
        with self.assertRaisesRegex(LookupError, "unavailable"):
            self.generator.generate(
                self.plan(step),
                self.resolved(replace(step, agent_id="offline")),
            )

    def test_missing_required_capability_is_rejected(self) -> None:
        self.add_agent("general", ["response"])
        step = PlanStep("research", "Research", "Research", ("web.search",))
        with self.assertRaisesRegex(LookupError, "lacks required capabilities"):
            self.generator.generate(
                self.plan(step),
                self.resolved(replace(step, agent_id="general")),
            )

    def test_same_explicit_role_cannot_have_two_owners(self) -> None:
        self.add_agent("researcher-a", ["research"])
        self.add_agent("researcher-b", ["research"])
        first = PlanStep("source-a", "Research source A", "A", ("research",), role="research")
        second = PlanStep("source-b", "Research source B", "B", ("research",), role="RESEARCH")
        with self.assertRaisesRegex(AgentTeamConflictError, "assigned to both"):
            self.generator.generate(
                self.plan(first, second),
                self.resolved(
                    replace(first, agent_id="researcher-a"),
                    replace(second, agent_id="researcher-b"),
                ),
            )

    def test_parallel_wave_never_schedules_one_agent_twice(self) -> None:
        self.add_agent("generalist", ["research", "writing"])
        self.add_agent("reviewer", ["review"])
        first = PlanStep("research", "Research", "Research", ("research",))
        second = PlanStep("write", "Write", "Write", ("writing",))
        third = PlanStep("review", "Review", "Review", ("review",))
        plan = self.plan(first, second, third)
        team = self.generator.generate(
            plan,
            self.resolved(
                replace(first, agent_id="generalist"),
                replace(second, agent_id="generalist"),
                replace(third, agent_id="reviewer"),
            ),
        )

        wave = team.select_ready_wave((first, second, third), limit=2)

        self.assertEqual([step.id for step in wave], ["research", "review"])

    def test_resolved_step_set_must_match_plan(self) -> None:
        self.add_agent("general", ["response"])
        step = PlanStep("answer", "Answer", "Answer", ("response",))
        with self.assertRaisesRegex(ValueError, "match the execution plan"):
            self.generator.generate(self.plan(step), {})


if __name__ == "__main__":
    unittest.main()
