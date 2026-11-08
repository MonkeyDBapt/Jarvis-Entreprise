from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.agents import AgentTask
from jarvis.core import Agent
from jarvis.missions import MissionManager, MissionStatus, MissionStore
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class TeamRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return f"completed:{kwargs.get('task_id', 'unknown')}"


class DynamicTeamMissionIntegrationTests(unittest.TestCase):
    def test_generated_team_is_persisted_with_mission_and_steps(self) -> None:
        runtime = TeamRuntime()
        with tempfile.TemporaryDirectory() as directory:
            manager = MissionManager(MissionStore(Path(directory) / "missions.sqlite3"))
            orchestrator = JarvisOrchestrator(
                runtime=runtime,  # type: ignore[arg-type]
                mission_manager=manager,
                runtime_instance_id="team-integration-runtime",
            )
            orchestrator.register_agent(
                Agent(
                    id="researcher",
                    name="Researcher",
                    role="research",
                    capabilities=["research"],
                )
            )
            orchestrator.register_agent(
                Agent(
                    id="writer",
                    name="Writer",
                    role="writing",
                    capabilities=["writing"],
                )
            )
            orchestrator.lifecycle.activate("researcher")
            orchestrator.lifecycle.activate("writer")
            task = AgentTask(
                "dynamic-team-mission",
                metadata={
                    "steps": [
                        {
                            "id": "research",
                            "objective": "Collect verified facts",
                            "prompt": "Collect verified facts",
                            "required_capabilities": ["research"],
                            "role": "research",
                        },
                        {
                            "id": "write",
                            "objective": "Write the synthesis",
                            "prompt": "Write the synthesis",
                            "required_capabilities": ["writing"],
                            "role": "writing",
                            "depends_on": ["research"],
                        },
                    ]
                },
            )
            try:
                result = asyncio.run(
                    orchestrator.run(
                        OrchestrationRequest(
                            message="Prepare a verified report",
                            task_id="dynamic-team-mission",
                            planning=True,
                            task=task,
                            user_id="local-user",
                        )
                    )
                )
                missions = manager.list_missions(owner_id="local-user")
                self.assertEqual(len(missions), 1)
                mission = manager.get_mission(missions[0].id)
                self.assertEqual(mission.status, MissionStatus.COMPLETED)
                team = mission.metadata["agent_team"]
                self.assertEqual(
                    {member["agent_id"] for member in team["members"]},
                    {"researcher", "writer"},
                )
                steps = {step.id: step for step in mission.steps}
                self.assertEqual(steps["research"].metadata["agent_id"], "researcher")
                self.assertEqual(steps["write"].metadata["agent_id"], "writer")
                self.assertEqual(steps["write"].metadata["role"], "writing")
                self.assertEqual(steps["write"].depends_on, ("research",))
                self.assertIn("[research]", result)
                self.assertIn("[write]", result)
            finally:
                manager.close()

    def test_same_agent_steps_are_serialized_even_when_parallel_is_requested(self) -> None:
        runtime = TeamRuntime()
        orchestrator = JarvisOrchestrator(runtime=runtime)  # type: ignore[arg-type]
        orchestrator.register_agent(
            Agent(
                id="generalist",
                name="Generalist",
                role="assistant",
                capabilities=["research", "writing"],
            )
        )
        orchestrator.lifecycle.activate("generalist")
        task = AgentTask(
            "same-agent-parallel",
            metadata={
                "parallel": True,
                "max_parallel_steps": 3,
                "steps": [
                    {
                        "id": "research",
                        "objective": "Research",
                        "prompt": "Research",
                        "required_capabilities": ["research"],
                    },
                    {
                        "id": "write",
                        "objective": "Write",
                        "prompt": "Write",
                        "required_capabilities": ["writing"],
                    },
                ],
            },
        )

        asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Research then write",
                    task_id="same-agent-parallel",
                    planning=True,
                    task=task,
                )
            )
        )

        self.assertEqual(len(runtime.calls), 2)
        self.assertEqual(
            [call["task_id"] for call in runtime.calls],
            ["same-agent-parallel:research", "same-agent-parallel:write"],
        )


if __name__ == "__main__":
    unittest.main()
