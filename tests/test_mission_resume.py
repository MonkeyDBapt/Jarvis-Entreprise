from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis.core import Agent, AgentLifecycleManager, AgentRegistry
from jarvis.missions import MissionConflictError, MissionManager, MissionStatus, MissionStepSpec, MissionStore
from jarvis.orchestrator import JarvisOrchestrator


class StubRuntime:
    def chat(self, message: str, **kwargs) -> str:
        return "verified resumed output"


class MissionResumeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.store = MissionStore(Path(self.temporary.name) / "missions.sqlite3")
        self.manager = MissionManager(self.store)
        self.registry = AgentRegistry()
        self.registry.register(Agent(id="agent-1", name="Agent 1", role="test"))
        self.lifecycle = AgentLifecycleManager(self.registry)
        self.lifecycle.register("agent-1")
        self.lifecycle.activate("agent-1")
        self.orchestrator = JarvisOrchestrator(
            runtime=StubRuntime(),
            registry=self.registry,
            lifecycle=self.lifecycle,
            mission_manager=self.manager,
            runtime_instance_id="resume-runtime",
        )

    def tearDown(self) -> None:
        self.manager.close()
        self.temporary.cleanup()

    def create_mission(self, *, replay_safe: bool = True, capability_id=None):
        return self.manager.create_mission(
            "Resume a persisted model-only mission",
            (
                MissionStepSpec(
                    "step-1",
                    "Produce a verified result",
                    "Produce a verified result",
                    replay_safe=replay_safe,
                    metadata={
                        "agent_id": "agent-1",
                        "capability_id": capability_id,
                        "verification_contains": [],
                    },
                ),
            ),
            owner_id="local-user",
            metadata={"resume_context": {}},
        )

    def test_explicit_resume_executes_only_persisted_safe_model_steps(self) -> None:
        mission = self.create_mission()
        result = asyncio.run(self.orchestrator.resume_mission(mission.id))
        restored = self.manager.get_mission(mission.id)
        self.assertIn("verified resumed output", result)
        self.assertEqual(restored.status, MissionStatus.COMPLETED)
        self.assertEqual(restored.steps[0].status.value, "completed")
        self.assertTrue(restored.steps[0].result["resumed"])

    def test_resume_rejects_steps_not_explicitly_replay_safe(self) -> None:
        mission = self.create_mission(replay_safe=False)
        with self.assertRaises(MissionConflictError):
            asyncio.run(self.orchestrator.resume_mission(mission.id))
        self.assertEqual(self.manager.get_mission(mission.id).status, MissionStatus.PENDING)

    def test_resume_rejects_capability_steps_even_if_flagged_safe(self) -> None:
        mission = self.create_mission(replay_safe=True, capability_id="external.send")
        with self.assertRaises(MissionConflictError):
            asyncio.run(self.orchestrator.resume_mission(mission.id))
        self.assertEqual(self.manager.get_mission(mission.id).status, MissionStatus.PENDING)


if __name__ == "__main__":
    unittest.main()
