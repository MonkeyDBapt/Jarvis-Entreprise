from __future__ import annotations

import asyncio
import unittest

from jarvis.core import Agent
from jarvis.core.run_control import RunRegistry
from jarvis.intelligence import Model, ModelCapability, ModelRegistry, ModelUsageRequest
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.runtime import HermesChatError


def _model(identifier: str, **provider: str) -> Model:
    return Model(
        id=identifier, name=identifier, provider="test", model_id=f"{identifier}-v1",
        capabilities=(ModelCapability.TEXT_GENERATION,), configuration={"provider_configuration": provider},
    )


ONLINE = _model("a-online", hermes_provider="openai-api")
LOCAL = _model("b-local", hermes_provider="custom", base_url="http://127.0.0.1:11434/v1")
SECOND_LOCAL = _model("c-local", hermes_provider="lmstudio")


class _Runtime:
    controls_tools = True

    def __init__(self, failing: tuple[str, ...], tool: tuple[str, bool] | None, error: type[Exception]) -> None:
        self.failing, self.tool, self.error = failing, tool, error
        self.calls: list[str] = []

    def chat(self, message: str, *, model: str = "", on_tool_call=None, **_: object) -> str:
        self.calls.append(model)
        if self.tool is not None:
            on_tool_call(*self.tool)
        if model in self.failing:
            raise self.error("panne")
        return f"ok:{model}"


class OnlineModelTests(unittest.TestCase):
    def test_online_is_read_from_the_endpoint_then_the_provider(self) -> None:
        for expected, provider in (
            (True, {"hermes_provider": "anthropic"}),
            (True, {"hermes_provider": "custom", "base_url": "https://api.example.test/v1"}),
            (False, {"hermes_provider": "openai-api", "base_url": "http://localhost:1234/v1"}),
            (False, {"base_url": "http://192.168.1.20:11434/v1"}),
            (False, {"hermes_provider": "lmstudio"}),
            (False, {}),
        ):
            with self.subTest(provider=provider):
                self.assertIs(_model("m", **provider).online, expected)


class ModelLevelTests(unittest.TestCase):
    def _run(self, models, *, chosen=None, failing=(), tool=None, error=HermesChatError, grant=False):
        registry = ModelRegistry()
        for model in models:
            registry.register(model)
        self.runtime = _Runtime(failing, tool, error)
        orchestrator = JarvisOrchestrator(self.runtime, model_registry=registry)
        orchestrator.register_agent(Agent(id="agent", name="Agent"))
        orchestrator.lifecycle.activate("agent")
        if grant:
            orchestrator.security_controller.allow("agent", "execute", "hermes:terminal")
        with RunRegistry().track("run") as self.control:
            return asyncio.run(orchestrator.run(OrchestrationRequest(
                message="Bonjour", agent_id="agent", planning=False,
                model_usage=ModelUsageRequest(model_id=chosen),
            )))

    def test_automatic_choice_stays_local_even_after_a_failure(self) -> None:
        self.assertEqual(self._run((ONLINE, LOCAL)), "ok:b-local-v1")
        with self.assertRaises(RuntimeError):
            self._run((ONLINE, LOCAL), failing=("b-local-v1",))
        self.assertEqual(self.runtime.calls, ["b-local-v1"])

    def test_online_only_registry_still_answers(self) -> None:
        self.assertEqual(self._run((ONLINE,)), "ok:a-online-v1")

    def test_chosen_online_model_is_used_then_replaced_locally(self) -> None:
        self.assertEqual(self._run((ONLINE, LOCAL), chosen="a-online"), "ok:a-online-v1")
        self.assertIsNone(self.control.replaced_model)
        self.assertEqual(self._run((ONLINE, LOCAL), chosen="a-online", failing=("a-online-v1",)), "ok:b-local-v1")
        self.assertEqual(self.control.replaced_model, "a-online-v1")

    def test_chosen_local_model_is_not_replaced(self) -> None:
        with self.assertRaisesRegex(HermesChatError, "panne"):
            self._run((ONLINE, LOCAL, SECOND_LOCAL), chosen="b-local", failing=("b-local-v1",))
        self.assertEqual(self.runtime.calls, ["b-local-v1"])

    def test_request_is_not_repeated_after_a_tool_acted(self) -> None:
        for case in (
            {"tool": ("terminal", True)},
            {"error": TimeoutError, "grant": True},
        ):
            with self.subTest(case=case), self.assertRaises(Exception):
                self._run((ONLINE, LOCAL), chosen="a-online", failing=("a-online-v1",), **case)
            self.assertEqual(self.runtime.calls, ["a-online-v1"])
        self._run((ONLINE, LOCAL), chosen="a-online", failing=("a-online-v1",), tool=("web_search", True))
        self.assertEqual(len(self.runtime.calls), 2)


if __name__ == "__main__":
    unittest.main()
