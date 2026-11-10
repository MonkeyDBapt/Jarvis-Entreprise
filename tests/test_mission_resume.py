from __future__ import annotations

import asyncio
import tempfile
import time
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

    def create_mission(
        self,
        *,
        replay_safe: bool = True,
        capability_id=None,
        verification_contains=(),
        resume_context=None,
    ):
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
                        "verification_contains": list(verification_contains),
                    },
                ),
            ),
            owner_id="local-user",
            metadata={"resume_context": resume_context or {}},
        )

    def test_explicit_resume_executes_only_persisted_safe_model_steps(self) -> None:
        mission = self.create_mission()
        result = asyncio.run(self.orchestrator.resume_mission(mission.id))
        restored = self.manager.get_mission(mission.id)
        self.assertIn("verified resumed output", result)
        self.assertEqual(restored.status, MissionStatus.COMPLETED)
        self.assertEqual(restored.steps[0].status.value, "completed")
        self.assertTrue(restored.steps[0].result["resumed"])

    def test_concurrent_resume_requests_cannot_share_a_lease(self) -> None:
        class SlowRuntime:
            def chat(self, message: str, **kwargs) -> str:
                time.sleep(0.2)
                return "verified resumed output"

        mission = self.create_mission()
        first_orchestrator = JarvisOrchestrator(
            runtime=SlowRuntime(),
            registry=self.registry,
            lifecycle=self.lifecycle,
            mission_manager=self.manager,
            runtime_instance_id="same-process-runtime",
        )

        async def run_concurrent():
            first = asyncio.create_task(first_orchestrator.resume_mission(mission.id))
            await asyncio.sleep(0.05)
            with self.assertRaises(MissionConflictError):
                await self.orchestrator.resume_mission(mission.id)
            return await first

        result = asyncio.run(run_concurrent())
        self.assertIn("verified resumed output", result)
        self.assertEqual(self.manager.get_mission(mission.id).status, MissionStatus.COMPLETED)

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

    def test_resume_rechecks_authorization_before_claiming_mission(self) -> None:
        mission = self.create_mission(
            resume_context={
                "subject_id": "agent-1",
                "subject_type": "principal",
                "action": "execute",
                "resource": "mission:test",
                "authorization_scope": "global",
            }
        )
        with self.assertRaises(PermissionError):
            asyncio.run(self.orchestrator.resume_mission(mission.id))
        restored = self.manager.get_mission(mission.id)
        self.assertEqual(restored.status, MissionStatus.PENDING)
        self.assertIsNone(restored.lease_owner)

    def test_runtime_error_releases_safe_step_for_explicit_retry(self) -> None:
        class FailingRuntime:
            def chat(self, message: str, **kwargs) -> str:
                raise RuntimeError("simulated model transport interruption")

        mission = self.create_mission()
        failing = JarvisOrchestrator(
            runtime=FailingRuntime(),
            registry=self.registry,
            lifecycle=self.lifecycle,
            mission_manager=self.manager,
            runtime_instance_id="same-runtime",
        )
        with self.assertRaises(RuntimeError):
            asyncio.run(failing.resume_mission(mission.id))
        restored = self.manager.get_mission(mission.id)
        self.assertEqual(restored.status, MissionStatus.PENDING)
        self.assertIsNone(restored.lease_owner)
        self.assertEqual(restored.steps[0].status.value, "pending")
        self.assertIn(
            "mission.resume_attempt_released",
            [event.event_type for event in self.manager.list_events(mission.id)],
        )

    def test_failed_verification_never_marks_resumed_step_completed(self) -> None:
        mission = self.create_mission(verification_contains=("must-not-exist",))
        with self.assertRaises(RuntimeError):
            asyncio.run(self.orchestrator.resume_mission(mission.id))
        restored = self.manager.get_mission(mission.id)
        self.assertEqual(restored.status, MissionStatus.FAILED)
        self.assertEqual(restored.steps[0].status.value, "failed")


if __name__ == "__main__":
    unittest.main()
