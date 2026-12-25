from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from jarvis.core.run_control import RunRegistry
from jarvis.core import SecurityController
from jarvis.observability import AuditRecorder
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.pipeline import register_declared_agents
from jarvis.runtime import HermesAdapter, HermesChatError
from test_hermes_light_profile import run_bridge

REMOTE = {"message": "Bonjour", "model": "m", "base_url": "https://provider.example/v1"}


def call(identifier: str, name: str) -> dict[str, object]:
    return {"role": "assistant", "tool_calls": [{"id": identifier, "function": {"name": name, "arguments": "secret"}}]}


class _ToolRuntime:
    controls_tools = True

    def __init__(self, error: Exception | None = None) -> None:
        self.toolsets: list[list[str]] = []
        self.error = error

    def chat(self, message: str, **kwargs) -> str:
        self.toolsets.append(kwargs["toolsets"])
        kwargs["on_tool_call"]("terminal", bool(kwargs["toolsets"]))
        if self.error is not None:
            raise self.error
        return "ok"


class BridgeToolTests(unittest.TestCase):
    def test_only_web_is_open_by_default(self) -> None:
        _, kwargs, _ = run_bridge(dict(REMOTE))
        self.assertEqual(kwargs["enabled_toolsets"], ["web"])

    def test_granted_groups_are_added_and_unknown_ones_ignored(self) -> None:
        _, kwargs, _ = run_bridge({**REMOTE, "toolsets": ["terminal", "all", "hermes-cli", 3]})
        self.assertEqual(kwargs["enabled_toolsets"], ["web", "terminal"])
        for invalid in ("terminal", None, {"terminal": True}):
            _, kwargs, _ = run_bridge({**REMOTE, "toolsets": invalid})
            self.assertEqual(kwargs["enabled_toolsets"], ["web"])

    def test_light_profile_keeps_every_tool_closed(self) -> None:
        _, kwargs, _ = run_bridge(
            {**REMOTE, "toolsets": ["terminal"]}, environment={"JARVIS_HERMES_PROFILE": "light"}
        )
        self.assertEqual(kwargs["enabled_toolsets"], [])

    def test_calls_are_reported_without_arguments(self) -> None:
        messages = [call("1", "terminal"), call("2", "nom invalide !")]
        _, _, response = run_bridge(dict(REMOTE), result={"final_response": "ok", "messages": messages})
        self.assertEqual(response["tool_calls"], [
            {"name": "terminal", "allowed": False}, {"name": "unknown", "allowed": False},
        ])

    def test_calls_are_reported_when_the_turn_fails(self) -> None:
        result = {"failed": True, "error": "timed out", "messages": [call("1", "terminal")]}
        code, _, response = run_bridge(dict(REMOTE), result=result)
        self.assertEqual((code, response["failure"]), (1, "timeout"))
        self.assertEqual(response["tool_calls"], [{"name": "terminal", "allowed": False}])

    def test_external_agent_requires_the_terminal_grant(self) -> None:
        external = {"api_mode": "codex_app_server"}
        code, _, response = run_bridge(dict(REMOTE), agent_attributes=external)
        self.assertEqual((code, response), (1, {"failure": "external_agent"}))
        code, _, _ = run_bridge({**REMOTE, "toolsets": ["terminal"]}, agent_attributes=external)
        self.assertEqual(code, 0)


class AdapterToolTests(unittest.TestCase):
    def test_calls_are_forwarded_before_a_failure_is_raised(self) -> None:
        stdout = json.dumps({"failure": "timeout", "tool_calls": [{"name": "terminal", "allowed": True}, "x"]})
        seen: list[tuple[str, bool]] = []
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "run_agent.py").touch()
            completed = CompletedProcess(args=["uv"], returncode=1, stdout=stdout, stderr="")
            with patch("subprocess.run", return_value=completed) as run:
                with self.assertRaises(HermesChatError):
                    HermesAdapter(hermes_dir=directory, uv_executable="uv").chat(
                        "Bonjour", on_tool_call=lambda name, allowed: seen.append((name, allowed))
                    )
        self.assertEqual(seen, [("terminal", True)])
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["toolsets"], [])


class OrchestratorToolTests(unittest.IsolatedAsyncioTestCase):
    def _orchestrator(self, runtime: _ToolRuntime) -> tuple[JarvisOrchestrator, SecurityController, AuditRecorder]:
        audit = AuditRecorder()
        security = SecurityController(audit_recorder=audit)
        orchestrator = JarvisOrchestrator(runtime, security_controller=security, audit_recorder=audit)
        register_declared_agents(orchestrator)
        return orchestrator, security, audit

    async def test_grants_are_exact_and_revocable(self) -> None:
        runtime = _ToolRuntime()
        orchestrator, security, audit = self._orchestrator(runtime)
        request = OrchestrationRequest(message="Bonjour", agent_id="jarvis-assistant")
        security.allow("custom/autre", "execute", "hermes:file")
        security.allow("jarvis-assistant", "read", "hermes:file")
        await orchestrator.run(request)
        security.allow("jarvis-assistant", "execute", "hermes:terminal")
        await orchestrator.run(request)
        security.revoke("jarvis-assistant", "execute", "hermes:terminal")
        await orchestrator.run(request)
        self.assertEqual(runtime.toolsets, [[], ["terminal"], []])
        outcomes = [event.outcome for event in audit.events() if event.action == "hermes.tool"]
        self.assertEqual(outcomes, ["denied", "executed", "denied"])

    async def test_unattended_request_gets_no_granted_tool(self) -> None:
        runtime = _ToolRuntime()
        orchestrator, security, _ = self._orchestrator(runtime)
        security.allow("jarvis-assistant", "execute", "hermes:terminal")
        with RunRegistry().track("tache") as run:
            run.unattended = True
            await orchestrator.run(OrchestrationRequest(message="Bonjour", agent_id="jarvis-assistant"))
        self.assertEqual(runtime.toolsets, [[]])

    async def test_calls_are_audited_even_when_the_runtime_fails(self) -> None:
        orchestrator, _, audit = self._orchestrator(_ToolRuntime(HermesChatError("panne")))
        with self.assertRaises(Exception):
            await orchestrator.run(OrchestrationRequest(message="Bonjour", agent_id="jarvis-assistant"))
        self.assertEqual(len([event for event in audit.events() if event.action == "hermes.tool"]), 1)


if __name__ == "__main__":
    unittest.main()
