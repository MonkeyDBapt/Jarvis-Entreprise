from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.runtime import RuntimeServiceContainer, ServiceStatus


class RuntimeServiceContainerRegistryTests(unittest.TestCase):
    def test_container_registers_existing_services_without_starting_optional_services(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory}):
                container = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
                try:
                    services = {item.service_id: item for item in container.service_registry.discover()}
                    self.assertEqual(services["tool_environment"].status, ServiceStatus.AVAILABLE)
                    self.assertEqual(services["mission_manager"].status, ServiceStatus.STOPPED)
                    self.assertTrue(services["hermes_runtime"].managed_externally)
                    self.assertNotEqual(services["hermes_runtime"].status, ServiceStatus.INITIALIZING)
                    self.assertIs(container.service_registry.get("tool_environment"), container.tool_environment)
                    self.assertIsNone(container._mission_manager)
                    orchestrator = container.create_orchestrator()
                    self.assertIs(orchestrator.hermes_executor.runtime, container.hermes_adapter)
                finally:
                    container.close()

    def test_mission_manager_is_initialized_on_demand_and_stopped_on_container_close(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"JARVIS_DATA_DIR": directory}):
                container = RuntimeServiceContainer(workspace=Path(directory) / "workspace")
                manager = container.mission_manager
                self.assertIs(manager, container.service_registry.get("mission_manager"))
                self.assertEqual(
                    container.service_registry.status("mission_manager").status,
                    ServiceStatus.AVAILABLE,
                )
                container.close()
                self.assertEqual(
                    container.service_registry.status("mission_manager").status,
                    ServiceStatus.STOPPED,
                )


if __name__ == "__main__":
    unittest.main()
