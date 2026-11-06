from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.interfaces.contracts import InterfaceInput
from jarvis.orchestrator import JarvisOrchestrator
from jarvis.pipeline import ProcessingPipeline


class _UnusedRuntime:
    def chat(self, message: str, **kwargs) -> str:
        return "unused"


class _PipelineOrchestrator(JarvisOrchestrator):
    async def run(self, request):
        return "pipeline response"


class PipelineToolEnvironmentTests(unittest.TestCase):
    def test_pipeline_registers_tools_without_assigning_or_authorizing_them(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            workspace = Path(directory) / "workspace"
            with patch.dict(os.environ, {
                "JARVIS_DATA_DIR": str(data),
                "JARVIS_WORKSPACE": str(workspace),
                "JARVIS_TOOL_ALLOWED_HOSTS": "",
                "JARVIS_TOOL_ALLOWED_GITHUB_REPOSITORIES": "",
            }):
                orchestrator = _PipelineOrchestrator(runtime=_UnusedRuntime())
                pipeline = ProcessingPipeline("cli", orchestrator_factory=lambda: orchestrator)
                try:
                    output = asyncio.run(pipeline.process(InterfaceInput(
                        interface_id="cli",
                        payload={"message": "Bonjour JARVIS"},
                        request_id="pipeline-tool-environment",
                    )))
                finally:
                    pipeline.close()

        self.assertTrue(output.success, output.error)
        self.assertTrue(orchestrator.capability_registry.contains("file_read"))
        self.assertTrue(orchestrator.capability_registry.contains("http_get"))
        self.assertFalse(
            orchestrator.capability_assignment.has_capability("jarvis-assistant", "file_read")
        )
        self.assertFalse(
            orchestrator.security_controller.is_allowed(
                "jarvis-assistant", "read", "tool:file_read"
            )
        )
        self.assertFalse(
            orchestrator.security_controller.is_allowed(
                "jarvis-assistant", "read", "tool:http_get"
            )
        )


if __name__ == "__main__":
    unittest.main()
