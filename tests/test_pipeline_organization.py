from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.core import AgentLifecycleState
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline
from jarvis.interfaces.contracts import InterfaceInput


class StubRuntime:
    def chat(self, message: str, **kwargs) -> str:
        return "stub response"


class InspectingOrchestrator(JarvisOrchestrator):
    def __init__(self) -> None:
        super().__init__(runtime=StubRuntime())

    async def run(self, request):
        return "stub response"


class PipelineOrganizationBootstrapTests(unittest.TestCase):
    def test_pipeline_loads_custom_agents_and_persistent_team_membership(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            agents_path = Path(directory) / "agents.json"
            organization_path = Path(directory) / "organization.json"
            agents_path.write_text(json.dumps({
                "version": 1,
                "agents": [{
                    "id": "custom/finance-analyst",
                    "name": "Finance analyst",
                    "role": "finance",
                    "description": "Analyse financial information.",
                    "capabilities": ["finance.analysis"],
                }],
            }), encoding="utf-8")
            organization_path.write_text(json.dumps({
                "version": 1,
                "poles": [{
                    "id": "finance",
                    "name": "Finance",
                    "teams": [{
                        "id": "analysis",
                        "name": "Analysis",
                        "agent_ids": ["custom/finance-analyst", "jarvis-assistant"],
                    }],
                }],
            }), encoding="utf-8")
            orchestrators = []

            def factory():
                orchestrator = InspectingOrchestrator()
                orchestrators.append(orchestrator)
                return orchestrator

            value = InterfaceInput(
                interface_id="api",
                payload={"message": "Prepare a financial report"},
                request_id="organization-bootstrap",
            )
            with patch.dict("os.environ", {
                "JARVIS_CUSTOM_AGENTS_CONFIG": str(agents_path),
                "JARVIS_ORGANIZATION_CONFIG": str(organization_path),
                "JARVIS_DATA_DIR": directory,
            }):
                pipeline = ProcessingPipeline("api", orchestrator_factory=factory)
                try:
                    output = asyncio.run(pipeline.process(value))
                finally:
                    pipeline.close()

        self.assertTrue(output.success, output.error)
        orchestrator = orchestrators[0]
        team = orchestrator.organization.get_team("finance", "analysis")
        self.assertEqual({agent.id for agent in team.agents}, {"custom/finance-analyst", "jarvis-assistant"})
        self.assertEqual(
            orchestrator.lifecycle.get_state("custom/finance-analyst"),
            AgentLifecycleState.REGISTERED,
        )
        self.assertFalse(orchestrator.lifecycle.is_active("custom/finance-analyst"))

    def test_a_disabled_or_deleted_member_is_left_out_without_blocking_the_request(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            agents_path = Path(directory) / "agents.json"
            organization_path = Path(directory) / "organization.json"
            agents_path.write_text(json.dumps({
                "version": 1,
                "agents": [{"id": "custom/disabled", "name": "Disabled", "enabled": False}],
            }), encoding="utf-8")
            organization_path.write_text(json.dumps({
                "version": 1,
                "poles": [{
                    "id": "ops",
                    "name": "Operations",
                    "teams": [{"id": "team", "name": "Team", "agent_ids": ["custom/disabled", "custom/deleted", "jarvis-assistant"]}],
                }],
            }), encoding="utf-8")
            orchestrators = []

            def factory():
                orchestrators.append(InspectingOrchestrator())
                return orchestrators[-1]

            value = InterfaceInput(
                interface_id="api",
                payload={"message": "Do work"},
                request_id="organization-disabled-agent",
            )
            with patch.dict("os.environ", {
                "JARVIS_CUSTOM_AGENTS_CONFIG": str(agents_path),
                "JARVIS_ORGANIZATION_CONFIG": str(organization_path),
                "JARVIS_DATA_DIR": directory,
            }):
                pipeline = ProcessingPipeline("api", orchestrator_factory=factory)
                try:
                    output = asyncio.run(pipeline.process(value))
                finally:
                    pipeline.close()
        self.assertTrue(output.success, output.error)
        team = orchestrators[0].organization.get_team("ops", "team")
        self.assertEqual([agent.id for agent in team.agents], ["jarvis-assistant"])
        self.assertFalse(orchestrators[0].registry.contains("custom/disabled"))


if __name__ == "__main__":
    unittest.main()
