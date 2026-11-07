from __future__ import annotations

import asyncio
import unittest

from jarvis.core import Agent, Organization, OrganizationManager, Pole, Team
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class MultiAgentRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        task_id = str(kwargs.get("task_id", ""))
        return f"ok:{task_id}"


class MultiAgentOrganizationTests(unittest.TestCase):
    def test_registered_custom_agent_is_activated_for_planned_coordination(self) -> None:
        from jarvis.agents import AgentTask

        runtime = MultiAgentRuntime()
        orchestrator = JarvisOrchestrator(runtime)
        orchestrator.register_agent(
            Agent(
                id="custom/researcher",
                name="Researcher",
                role="research",
                capabilities=["research"],
            )
        )
        task = AgentTask(
            task_id="custom-plan",
            metadata={
                "steps": [{
                    "id": "research-step",
                    "objective": "research",
                    "prompt": "Research the supplied topic",
                    "required_capabilities": ["research"],
                }]
            },
        )
        request = OrchestrationRequest(
            message="Prepare a research summary",
            task_id="custom-plan",
            task=task,
            planning=True,
        )

        result = asyncio.run(orchestrator.run(request))

        self.assertIn("[research-step]", result)
        self.assertEqual(len(runtime.calls), 1)
        self.assertEqual(
            runtime.calls[0]["task_id"],
            "custom-plan:research-step",
        )
        self.assertTrue(orchestrator.lifecycle.is_active("custom/researcher"))

    def test_complex_plan_is_distributed_and_results_are_recovered(self) -> None:
        runtime = MultiAgentRuntime()
        organization = OrganizationManager(Organization("jarvis", "JARVIS Enterprise"))
        organization.add_pole(Pole("research", "Research"))
        organization.add_team("research", Team("analysis", "Analysis"))
        organization.add_team("research", Team("writing", "Writing"))

        orchestrator = JarvisOrchestrator(runtime, organization=organization.organization)
        orchestrator.register_agent(
            Agent(id="researcher", name="Researcher", role="research", capabilities=["research"])
        )
        orchestrator.register_agent(
            Agent(id="writer", name="Writer", role="writer", capabilities=["writing"])
        )
        orchestrator.lifecycle.activate("researcher")
        orchestrator.lifecycle.activate("writer")
        organization.get_team("research", "analysis").add_agent(orchestrator.registry.get("researcher"))
        organization.get_team("research", "writing").add_agent(orchestrator.registry.get("writer"))

        task = {
            "steps": [
                {
                    "id": "research-step",
                    "objective": "collect facts",
                    "prompt": "collect facts",
                    "required_capabilities": ["research"],
                },
                {
                    "id": "writing-step",
                    "objective": "write synthesis",
                    "prompt": "write synthesis",
                    "required_capabilities": ["writing"],
                },
            ]
        }
        request = OrchestrationRequest(
            message="prepare a complex deliverable",
            task_id="complex-1",
            planning=True,
        )
        request = OrchestrationRequest(**{**request.__dict__, "task": __import__("jarvis.agents", fromlist=["AgentTask"]).AgentTask("complex-1", metadata=task)})

        result = asyncio.run(orchestrator.run(request))

        self.assertEqual([call["task_id"] for call in runtime.calls], ["complex-1:research-step", "complex-1:writing-step"])
        self.assertIn("ok:complex-1:research-step", str(runtime.calls[1]["message"]))
        self.assertIn("[research-step]", result)
        self.assertIn("[writing-step]", result)


if __name__ == "__main__":
    unittest.main()
