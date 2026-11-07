from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.interfaces.contracts import InterfaceInput
from jarvis.missions import MissionManager, MissionStore, MissionStatus, MissionStepSpec
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline
from jarvis.runtime import RuntimeServiceContainer


class StubRuntime:
    def chat(self, message: str, **kwargs) -> str:
        return "runtime service response"


class FailingRuntime:
    def __init__(self):
        self.calls = 0

    def chat(self, message: str, **kwargs) -> str:
        self.calls += 1
        if self.calls == 1:
            return "planner fallback"
        raise RuntimeError("simulated runtime interruption")


class RuntimeServiceContainerTests(unittest.TestCase):
    def test_orchestrators_are_isolated_but_share_tool_environment_security(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            services = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
            try:
                first = services.create_orchestrator()
                second = services.create_orchestrator()
                self.assertIsNot(first, second)
                self.assertIs(first.security_controller, services.security_controller)
                self.assertIs(second.security_controller, services.security_controller)
                first.register_tool_environment(services.tool_environment)
                second.register_tool_environment(services.tool_environment)
                self.assertIs(first.security_controller, second.security_controller)
            finally:
                services.close()

    def test_runtime_container_shares_durable_mission_manager(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory}):
                services = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
                try:
                    first = services.create_orchestrator()
                    second = services.create_orchestrator()
                    self.assertIs(first.mission_manager, second.mission_manager)
                    mission = services.mission_manager.create_mission(
                        "Persistent runtime mission",
                        (
                            MissionStepSpec(
                                "step", "Check persistence", "Check persistence"
                            ),
                        ),
                        owner_id="local-user",
                    )
                    self.assertEqual(
                        services.mission_manager.get_mission(mission.id).status,
                        MissionStatus.PENDING,
                    )
                    self.assertEqual(
                        services.mission_manager.list_missions(owner_id="local-user")[0].id,
                        mission.id,
                    )
                finally:
                    services.close()

    def test_interrupted_step_is_quarantined_for_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = MissionManager(MissionStore(Path(directory) / "missions.sqlite3"))
            orchestrator = JarvisOrchestrator(
                runtime=FailingRuntime(),
                mission_manager=manager,
                runtime_instance_id="interrupted-runtime",
            )
            pipeline = ProcessingPipeline("api", orchestrator_factory=lambda: orchestrator)
            try:
                value = InterfaceInput(
                    interface_id="api",
                    payload={"message": "Perform a planned action", "planning": True},
                    request_id="mission-interrupted",
                )
                output = asyncio.run(pipeline.process(value))
                self.assertFalse(output.success)
                missions = manager.list_missions(owner_id="local-user")
                self.assertEqual(len(missions), 1)
                self.assertEqual(missions[0].status.value, "waiting_reconciliation")
                self.assertEqual(missions[0].steps[0].status.value, "needs_reconciliation")
            finally:
                pipeline.close()
                manager.close()

    def test_pipeline_records_completed_planned_mission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = MissionStore(Path(directory) / "missions.sqlite3")
            manager = MissionManager(store)
            orchestrator = JarvisOrchestrator(
                runtime=StubRuntime(),
                mission_manager=manager,
                runtime_instance_id="test-runtime",
            )
            pipeline = ProcessingPipeline(
                "api",
                orchestrator_factory=lambda: orchestrator,
            )
            try:
                value = InterfaceInput(
                    interface_id="api",
                    payload={"message": "Prepare a concise report", "planning": True},
                    request_id="mission-pipeline",
                )
                output = asyncio.run(pipeline.process(value))
                self.assertTrue(output.success, output.error)
                missions = manager.list_missions(owner_id="local-user")
                self.assertEqual(len(missions), 1)
                self.assertEqual(missions[0].status, MissionStatus.COMPLETED)
                self.assertEqual(missions[0].steps[0].status.value, "completed")
            finally:
                pipeline.close()
                manager.close()

    def test_closed_container_refuses_new_orchestrators(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            services = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
            services.close()
            with self.assertRaises(RuntimeError):
                services.create_orchestrator()

    def test_pipeline_reuses_shared_tool_environment_without_rebuilding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            services = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
            pipeline = ProcessingPipeline(
                "api",
                orchestrator_factory=lambda: JarvisOrchestrator(
                    runtime=StubRuntime(),
                    security_controller=services.security_controller,
                ),
                tool_environment=services.tool_environment,
            )
            try:
                value = InterfaceInput(
                    interface_id="api",
                    payload={"message": "Bonjour"},
                    request_id="shared-runtime-services",
                )
                with patch(
                    "jarvis.pipeline.build_tool_environment",
                    side_effect=AssertionError("tool environment must not be rebuilt"),
                ):
                    output = asyncio.run(pipeline.process(value))
                self.assertTrue(output.success, output.error)
                self.assertEqual(output.payload["response"], "runtime service response")
            finally:
                pipeline.close()
                services.close()


if __name__ == "__main__":
    unittest.main()
