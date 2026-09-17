import asyncio
import unittest
from unittest.mock import patch

from jarvis.interfaces.cli import build_input, build_parser, run_cli


class _FakeOrchestrator:
    def __init__(self, *args, **kwargs):
        self.agents = []

    def register_agent(self, agent) -> None:
        self.agents.append(agent)

    async def run(self, request) -> str:
        self.request = request
        return f"JARVIS: {request.message}"


class CliExecutionTests(unittest.TestCase):
    def test_cli_execution_reaches_orchestrator_and_returns_response(self) -> None:
        args = build_parser().parse_args(
            ["Bonjour JARVIS", "--model", "test-model", "--session-id", "session-1"]
        )
        value = build_input(args)

        with patch("jarvis.interfaces.cli.JarvisOrchestrator", _FakeOrchestrator):
            output = asyncio.run(run_cli(value))

        self.assertTrue(output.success)
        self.assertEqual(output.interface_id, "cli")
        self.assertEqual(output.session_id, "session-1")
        self.assertEqual(output.payload["response"], "JARVIS: Bonjour JARVIS")

    def test_cli_execution_converts_runtime_failure_to_interface_error(self) -> None:
        class _FailingOrchestrator(_FakeOrchestrator):
            async def run(self, request) -> str:
                raise RuntimeError("runtime unavailable")

        args = build_parser().parse_args(["Bonjour JARVIS"])
        value = build_input(args)

        with patch("jarvis.interfaces.cli.JarvisOrchestrator", _FailingOrchestrator):
            output = asyncio.run(run_cli(value))

        self.assertFalse(output.success)
        self.assertEqual(output.error, "runtime unavailable")


if __name__ == "__main__":
    unittest.main()
