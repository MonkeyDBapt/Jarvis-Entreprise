import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jarvis.interfaces import cli
from jarvis.interfaces.cli import build_input, build_parser, build_request


class CliInterfaceTests(unittest.TestCase):
    def test_default_runtime_injects_the_shared_skills_service(self) -> None:
        class Services:
            tool_environment = object()
            skills = object()
            closed = False

            def close(self) -> None:
                self.closed = True

        class Pipeline:
            def __init__(self, *args, **kwargs) -> None:
                self.arguments = kwargs
                self.closed = False

            async def process(self, value):
                return SimpleNamespace(success=True)

            def close(self) -> None:
                self.closed = True

        services = Services()
        pipeline = Pipeline()
        value = build_input(build_parser().parse_args(["bonjour"]))
        with patch.object(cli, "RuntimeServiceContainer", return_value=services), patch.object(
            cli, "ProcessingPipeline", return_value=pipeline
        ):
            output = asyncio.run(cli.run_cli(value))

        self.assertTrue(output.success)
        self.assertIs(pipeline.arguments["tool_environment"], services.tool_environment)
        self.assertIs(pipeline.arguments["skills"], services.skills)
        self.assertTrue(pipeline.closed)
        self.assertTrue(services.closed)

    def test_parser_builds_normalized_input(self) -> None:
        args = build_parser().parse_args(
            ["bonjour", "--model", "test-model", "--session-id", "session-1", "--task-id", "task-1", "--agent-id", "custom/researcher"]
        )
        value = build_input(args)

        self.assertEqual(value.interface_id, "cli")
        self.assertEqual(value.payload["message"], "bonjour")
        self.assertEqual(value.payload["model"], "test-model")
        self.assertEqual(value.payload["agent_id"], "custom/researcher")
        self.assertEqual(value.session_id, "session-1")

    def test_input_is_converted_to_orchestration_request(self) -> None:
        args = build_parser().parse_args(["bonjour", "--model", "test-model"])
        request = build_request(build_input(args))

        self.assertEqual(request.message, "bonjour")
        self.assertEqual(request.model, "test-model")
        self.assertIsNone(request.session_id)
        self.assertIsNone(request.task_id)

    def test_parser_requires_message(self) -> None:
        with self.assertRaises(SystemExit):
            build_parser().parse_args([])


if __name__ == "__main__":
    unittest.main()
