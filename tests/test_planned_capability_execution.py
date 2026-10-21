from __future__ import annotations

import asyncio
import unittest

from jarvis.agents import AgentTask, create_first_operational_agent
from jarvis.core import Agent
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.orchestrator.planning import ExecutionPlan, PlanStep, RuntimePlanner


class FakeRuntime:
    def __init__(self, response: str = "unused") -> None:
        self.response = response
        self.calls: list[str] = []

    def chat(self, message: str, **kwargs) -> str:
        self.calls.append(message)
        return self.response


class StaticCapabilityPlanner:
    def __init__(self, capability_id: str, payload: object) -> None:
        self.capability_id = capability_id
        self.payload = payload
        self.available_capabilities: list[str] = []

    def plan(self, goal: str, *, task=None) -> ExecutionPlan:
        self.available_capabilities = list(
            task.metadata.get("available_capabilities", ())
        ) if task is not None else []
        return ExecutionPlan(
            goal,
            "explicit test plan",
            (
                PlanStep(
                    "capability-step",
                    "execute a capability",
                    "unused by the capability handler",
                    capability_id=self.capability_id,
                    capability_payload=self.payload,
                    verification_contains=("4",),
                ),
            ),
        )

    def revise(self, plan, *, failed_step, failure, completed_results=()):
        raise AssertionError("This test plan should not require revision")


class PlannedCapabilityExecutionTests(unittest.TestCase):
    def test_planned_builtin_capability_executes_through_security_boundary(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, planner=StaticCapabilityPlanner("calculator", "2+2"))
        operational_agent = create_first_operational_agent(orchestrator)
        operational_agent.prepare()

        result = asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Calculate 2 + 2",
                    agent_id="jarvis-assistant",
                    planning=True,
                )
            )
        )

        self.assertIn("[capability-step]\n4", result)
        self.assertIn("calculator", orchestrator.planner.available_capabilities)
        self.assertEqual(runtime.calls, [])

    def test_automatic_agent_selection_chooses_authorized_capability_agent(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, planner=StaticCapabilityPlanner("calculator", "2+2"))
        create_first_operational_agent(orchestrator).prepare()
        more_capable_but_unassigned = Agent(
            id="custom/unassigned",
            name="Unassigned",
            role="assistant",
            capabilities=["alpha", "beta", "gamma"],
        )
        orchestrator.register_agent(more_capable_but_unassigned)
        orchestrator.lifecycle.activate(more_capable_but_unassigned.id)

        result = asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Calculate 2 + 2",
                    planning=True,
                )
            )
        )

        self.assertIn("[capability-step]\n4", result)
        self.assertEqual(runtime.calls, [])

    def test_planned_capability_cannot_run_for_agent_without_assignment(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, planner=StaticCapabilityPlanner("calculator", "2+2"))
        create_first_operational_agent(orchestrator).prepare()
        unauthorized = Agent(id="custom/unassigned", name="Unassigned", role="assistant")
        orchestrator.register_agent(unauthorized)
        orchestrator.lifecycle.activate(unauthorized.id)

        with self.assertRaises(PermissionError):
            asyncio.run(
                orchestrator.run(
                    OrchestrationRequest(
                        message="Calculate 2 + 2",
                        agent_id=unauthorized.id,
                        planning=True,
                    )
                )
            )

    def test_runtime_planner_receives_registered_capability_ids_and_payload(self) -> None:
        runtime = FakeRuntime(
            '{"analysis":"calculate","strategy":"model","steps":['
            '{"id":"calc","objective":"calculate","prompt":"Calculate 2 + 2",'
            '"capability_id":"calculator","capability_payload":"2+2",'
            '"verification_contains":["4"]}]}'
        )
        planner = RuntimePlanner(runtime)
        task = AgentTask(
            task_id="task-1",
            metadata={"available_capabilities": ["calculator", "time_now"]},
        )

        plan = planner.plan("Calculate 2 + 2", task=task)

        self.assertEqual(plan.steps[0].capability_id, "calculator")
        self.assertEqual(plan.steps[0].capability_payload, "2+2")
        self.assertIn("Available executable capability IDs", runtime.calls[0])
        self.assertIn("calculator", runtime.calls[0])

    def test_capability_payload_must_be_bounded_json_data(self) -> None:
        with self.assertRaisesRegex(ValueError, "valid JSON data"):
            PlanStep(
                "bad",
                "bad payload",
                "bad payload",
                capability_id="calculator",
                capability_payload={"expression": object()},
            )
        with self.assertRaisesRegex(ValueError, "65536 bytes"):
            PlanStep(
                "large",
                "large payload",
                "large payload",
                capability_id="calculator",
                capability_payload="x" * 70_000,
            )


if __name__ == "__main__":
    unittest.main()
