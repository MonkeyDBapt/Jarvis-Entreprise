from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.agents import AgentTask
from jarvis.core.run_control import RunCancelled, RunControl, RunRegistry, current_run
from jarvis.interfaces.api import ApiApplication
from jarvis.missions import MissionManager, MissionStatus, MissionStepSpec, MissionStore, StepStatus
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.pipeline import register_declared_agents
from jarvis.runtime.bridge_process import run_bridge

BRIDGE = """
import json, sys, time
request = json.loads(sys.stdin.readline())
print(json.dumps({"delta": "bon"}), flush=True)
if request["wait"]:
    sys.stdin.read()
    open(request["proof"], "w").close()
    sys.exit(130)
print(json.dumps({"delta": None}), flush=True)
print(json.dumps({"final_response": "bonjour"}), flush=True)
"""


class RegistryTests(unittest.TestCase):
    def test_a_run_is_reachable_only_while_it_lasts(self) -> None:
        registry = RunRegistry()
        self.assertFalse(registry.cancel("a"))
        with registry.track("a") as control:
            self.assertIs(current_run(), control)
            with self.assertRaises(ValueError), registry.track("a"):
                pass
            self.assertTrue(registry.cancel("a"))
            with self.assertRaises(RunCancelled):
                control.raise_if_cancelled()
        self.assertIsNone(current_run())
        self.assertTrue(control.finished.is_set())
        self.assertFalse(registry.cancel("a"))


class BridgeProcessTests(unittest.TestCase):
    def _run(self, control: RunControl, *, wait: bool, timeout: float = 30) -> tuple[subprocess.CompletedProcess[str], bool]:
        with tempfile.TemporaryDirectory() as directory:
            proof = Path(directory, "stopped")
            try:
                return run_bridge(
                    [sys.executable, "-c", BRIDGE],
                    json.dumps({"wait": wait, "proof": str(proof)}),
                    cwd=Path(directory), env=os.environ.copy(), timeout=timeout, control=control,
                ), proof.exists()
            finally:
                self.stopped_by_itself = proof.exists()

    def test_pieces_are_separated_from_the_final_answer(self) -> None:
        seen: list[str | None] = []
        control = RunControl(seen.append)
        control.answering = True
        completed, _ = self._run(control, wait=False)
        self.assertEqual(seen, ["bon", None])
        self.assertEqual(json.loads(completed.stdout), {"final_response": "bonjour"})

    def test_stop_lets_the_bridge_end_by_itself(self) -> None:
        control = RunControl()
        threading.Timer(1, control.cancel).start()
        started = time.monotonic()
        with self.assertRaises(RunCancelled):
            self._run(control, wait=True)
        self.assertLess(time.monotonic() - started, 5)
        self.assertTrue(self.stopped_by_itself)

    def test_timeout_also_ends_the_bridge(self) -> None:
        with self.assertRaises(subprocess.TimeoutExpired):
            self._run(RunControl(), wait=True, timeout=1)
        self.assertTrue(self.stopped_by_itself)


class _WaitingRuntime:
    """Runtime working until its request is stopped."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.calls = 0

    def chat(self, message: str, **_: object) -> str:
        self.calls += 1
        self.started.set()
        run = current_run()
        assert run is not None
        if not run.wait(20):
            raise AssertionError("never stopped")
        raise RunCancelled()


class MissionStopTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.manager = MissionManager(MissionStore(Path(directory.name, "missions.sqlite3")))
        self.addCleanup(self.manager.close)

    def test_running_mission_is_stopped_and_recorded(self) -> None:
        runtime = _WaitingRuntime()
        registry = RunRegistry()
        orchestrator = JarvisOrchestrator(runtime, mission_manager=self.manager)
        register_declared_agents(orchestrator)
        request = OrchestrationRequest(
            message="Prépare un rapport",
            planning=True,
            task=AgentTask("rapport", metadata={"steps": (
                {"id": "one", "objective": "Un", "prompt": "Un"},
                {"id": "two", "objective": "Deux", "prompt": "Deux", "depends_on": ["one"]},
            )}),
        )

        def stop() -> None:
            runtime.started.wait(20)
            self.assertIsNotNone(registry.cancel_mission(self.manager.list_missions()[0].id))

        stopper = threading.Thread(target=stop)
        stopper.start()
        with registry.track("request"), self.assertRaises(RunCancelled):
            asyncio.run(orchestrator.run(request))
        stopper.join()
        mission = self.manager.get_mission(self.manager.list_missions()[0].id)
        self.assertEqual(mission.status, MissionStatus.CANCELLED)
        self.assertEqual({step.status for step in mission.steps}, {StepStatus.CANCELLED})
        self.assertEqual(runtime.calls, 1)
        outcomes = [event.outcome for event in orchestrator.audit_recorder.events()]
        self.assertIn("cancelled", outcomes)
        self.assertNotIn("failure", outcomes)

    def test_capability_step_still_requires_reconciliation(self) -> None:
        mission = self.manager.create_mission(
            "But",
            (MissionStepSpec("send", "Envoyer", "Envoyer", metadata={"capability_id": "mail"}),
             MissionStepSpec("report", "Rapport", "Rapport", ("send",))),
            owner_id="local-user",
        )
        self.manager.claim_mission(mission.id, "runtime")
        self.manager.start_step(mission.id, "send", "runtime")
        stopped = self.manager.cancel_running_mission(mission.id, "runtime", actor_id="local-user")
        self.assertEqual(stopped.status, MissionStatus.WAITING_RECONCILIATION)
        self.assertEqual(
            [step.status for step in stopped.steps],
            [StepStatus.NEEDS_RECONCILIATION, StepStatus.CANCELLED],
        )


class ApiStopTests(unittest.TestCase):
    def test_stopped_request_is_reported_as_cancelled(self) -> None:
        runtime = _WaitingRuntime()
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"JARVIS_DATA_DIR": directory}):
            application = ApiApplication(orchestrator_factory=lambda: JarvisOrchestrator(runtime))
            stopper = threading.Thread(
                target=lambda: runtime.started.wait(20) and application.cancel_request("demande")
            )
            stopper.start()
            output = asyncio.run(application.handle_request({"message": "Bonjour", "request_id": "demande"}))
            stopper.join()
            application.close()
        self.assertFalse(output.success)
        self.assertEqual(output.metadata["error_type"], "cancelled")
        self.assertEqual(runtime.calls, 1)
        self.assertFalse(application.cancel_request("demande"))


if __name__ == "__main__":
    unittest.main()
