from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.interfaces.contracts import InterfaceInput
from jarvis.pipeline import ProcessingPipeline


class FakeOrchestrator:
    def __init__(self) -> None:
        self.agents = []
        self.requests = []

    def register_agent(self, agent) -> None:
        self.agents.append(agent)

    async def run(self, request):
        self.requests.append(request)
        return f"handled: {request.message}"


class ProcessingPipelineTests(unittest.TestCase):
    def test_pipeline_transforms_and_processes_request(self) -> None:
        orchestrator = FakeOrchestrator()
        value = InterfaceInput(
            interface_id="cli",
            payload={
                "message": "Bonjour JARVIS",
                "model": "test-model",
                "task_id": "task-1",
            },
            request_id="request-1",
            correlation_id="corr-1",
            session_id="session-1",
        )

        output = asyncio.run(
            ProcessingPipeline("cli", orchestrator_factory=lambda: orchestrator).process(value)
        )

        self.assertTrue(output.success)
        self.assertEqual(output.payload["response"], "handled: Bonjour JARVIS")
        self.assertEqual(output.request_id, "request-1")
        self.assertEqual(output.correlation_id, "corr-1")
        self.assertEqual(output.session_id, "session-1")
        self.assertEqual(len(orchestrator.requests), 1)
        self.assertEqual(orchestrator.requests[0].task_id, "task-1")
        self.assertEqual(len(orchestrator.agents), 1)
        self.assertEqual(orchestrator.agents[0].configuration["model"], "test-model")

    def test_pipeline_registers_explicitly_selected_custom_agent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "agents": [{
                    "id": "custom/researcher",
                    "name": "Researcher",
                    "role": "research assistant",
                    "description": "Summarize supplied sources.",
                    "capabilities": ["research.summarize"],
                    "model": "qwen3:4b",
                }],
            }), encoding="utf-8")
            orchestrator = FakeOrchestrator()
            value = InterfaceInput(
                interface_id="cli",
                payload={"message": "Analyse ces sources", "agent_id": "custom/researcher"},
                request_id="request-custom-agent",
            )
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                output = asyncio.run(
                    ProcessingPipeline("cli", orchestrator_factory=lambda: orchestrator).process(value)
                )

        self.assertTrue(output.success)
        self.assertEqual(orchestrator.requests[0].agent_id, "custom/researcher")
        custom = next(agent for agent in orchestrator.agents if agent.id == "custom/researcher")
        self.assertEqual(custom.configuration["model"], "qwen3:4b")
        self.assertEqual(custom.role, "research assistant")

    def test_pipeline_rejects_missing_or_disabled_custom_agent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "agents.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "agents": [{"id": "custom/disabled", "name": "Disabled", "enabled": False}],
            }), encoding="utf-8")
            value = InterfaceInput(
                interface_id="cli",
                payload={"message": "Do work", "agent_id": "custom/disabled"},
                request_id="request-disabled-agent",
            )
            with patch.dict("os.environ", {"JARVIS_CUSTOM_AGENTS_CONFIG": str(manifest)}):
                output = asyncio.run(
                    ProcessingPipeline("cli", orchestrator_factory=FakeOrchestrator).process(value)
                )

        self.assertFalse(output.success)
        self.assertIn("absent, désactivé ou invalide", output.error or "")

    def test_pipeline_builds_personality_profile_from_preferences(self) -> None:
        pipeline = ProcessingPipeline("api", orchestrator_factory=FakeOrchestrator)
        try:
            request = pipeline.build_request(InterfaceInput(
                interface_id="api",
                payload={
                    "message": "Explain this",
                    "preferences": {"language": "en", "tone": "analytical", "detail": "detailed"},
                },
                request_id="request-preferences",
            ))
            self.assertEqual(request.personality_profile.language, "English")
            self.assertEqual(request.personality_profile.tone, "analytique, structuré et méthodique")
            self.assertEqual(request.personality_profile.detail_level, "détaillé")
        finally:
            pipeline.close()

    def test_pipeline_builds_explicit_model_usage_from_registry_id(self) -> None:
        document = {
            "models": [{
                "id": "reasoner",
                "name": "Reasoner",
                "provider": "local",
                "model_id": "provider-reasoner-v1",
                "model_type": "reasoning",
                "capabilities": ["text_generation", "reasoning"],
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "models.json"
            config.write_text(json.dumps(document), encoding="utf-8")
            with patch.dict("os.environ", {"JARVIS_MODELS_CONFIG": str(config)}):
                pipeline = ProcessingPipeline("api", orchestrator_factory=FakeOrchestrator)
                try:
                    request = pipeline.build_request(InterfaceInput(
                        interface_id="api",
                        payload={"message": "Raisonne", "model_selection_id": "reasoner"},
                        request_id="request-model-selection",
                        user_id="local-user",
                        project_id="project-1",
                    ))
                finally:
                    pipeline.close()
        self.assertEqual(request.model_usage.model_id, "reasoner")
        self.assertEqual(request.model_usage.model_type.value, "reasoning")
        self.assertEqual(request.user_id, "local-user")
        self.assertEqual(request.project_id, "project-1")

    def test_pipeline_normalizes_processing_errors(self) -> None:
        value = InterfaceInput(
            interface_id="cli",
            payload={"message": ""},
            request_id="request-2",
            session_id="session-2",
        )

        output = asyncio.run(
            ProcessingPipeline("cli", orchestrator_factory=FakeOrchestrator).process(value)
        )

        self.assertFalse(output.success)
        self.assertEqual(output.request_id, "request-2")
        self.assertEqual(output.session_id, "session-2")
        self.assertIn("message must be a non-empty string", output.error or "")

    def test_pipeline_rejects_wrong_interface_before_execution(self) -> None:
        value = InterfaceInput(
            interface_id="api",
            payload={"message": "Bonjour"},
            request_id="request-3",
        )

        with self.assertRaises(ValueError):
            asyncio.run(ProcessingPipeline("cli").process(value))


if __name__ == "__main__":
    unittest.main()
