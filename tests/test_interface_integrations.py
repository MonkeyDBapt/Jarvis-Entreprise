"""Cross-interface integration checks for Phase 12.6."""

from __future__ import annotations

import asyncio
import unittest

from jarvis.interfaces.api import ApiApplication, build_input as build_api_input, build_request as build_api_request
from jarvis.interfaces.cli import build_input as build_cli_input, build_parser, build_request as build_cli_request
from jarvis.interfaces.ui import INTERFACE_ID as UI_INTERFACE_ID, render, static_asset
from jarvis.orchestrator import OrchestrationRequest


class _FakeOrchestrator:
    def __init__(self) -> None:
        self.requests: list[OrchestrationRequest] = []

    async def run(self, request: OrchestrationRequest) -> str:
        self.requests.append(request)
        return "integration-ok"


class InterfaceIntegrationTests(unittest.TestCase):
    def test_cli_and_api_converge_on_orchestration_contract(self) -> None:
        cli_args = build_parser().parse_args(
            [
                "bonjour",
                "--model",
                "model-a",
                "--session-id",
                "session-1",
                "--task-id",
                "task-1",
            ]
        )
        cli_request = build_cli_request(build_cli_input(cli_args))

        api_value = build_api_input(
            {
                "message": "bonjour",
                "model": "model-a",
                "session_id": "session-1",
                "task_id": "task-1",
            }
        )
        api_request = build_api_request(api_value)

        self.assertEqual(cli_request, api_request)

    def test_api_adapter_calls_orchestrator_and_returns_interface_output(self) -> None:
        fake = _FakeOrchestrator()
        application = ApiApplication(orchestrator_factory=lambda: fake)

        output = asyncio.run(
            application.handle_request(
                {
                    "message": "bonjour",
                    "session_id": "session-1",
                    "task_id": "task-1",
                    "request_id": "request-1",
                    "correlation_id": "correlation-1",
                }
            )
        )

        self.assertTrue(output.success)
        self.assertEqual(output.interface_id, "api")
        self.assertEqual(output.request_id, "request-1")
        self.assertEqual(output.correlation_id, "correlation-1")
        self.assertEqual(output.session_id, "session-1")
        self.assertEqual(output.payload["response"], "integration-ok")
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(fake.requests[0].session_id, "session-1")
        self.assertEqual(fake.requests[0].task_id, "task-1")
        self.assertEqual(fake.requests[0].correlation_id, "correlation-1")

    def test_browser_ui_targets_api_without_runtime_dependency(self) -> None:
        html = render()
        api_js = static_asset("js/api.js")[1].decode("utf-8")
        app_js = static_asset("js/app.js")[1].decode("utf-8")

        self.assertEqual(UI_INTERFACE_ID, "ui")
        self.assertIn('type="module" src="/static/js/app.js"', html)
        self.assertIn('request("/v1/requests"', api_js)
        self.assertIn("session_id: sessionId", app_js)
        self.assertNotIn("Hermes", html)
        self.assertNotIn("JarvisOrchestrator", html)


if __name__ == "__main__":
    unittest.main()
