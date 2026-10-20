"""Focused tests for automatic resource selection."""

from __future__ import annotations

import asyncio
import unittest

from jarvis.agents import AgentTask
from jarvis.core import Agent
from jarvis.intelligence import Model, ModelCapability, ModelRegistry, ModelRouter, ModelType, ModelUsageRequest
from jarvis.orchestrator import DecisionEngine, DecisionMode, JarvisOrchestrator, OrchestrationRequest


class FakeRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return "ok"


class Step4DecisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = DecisionEngine()

    def test_simple_request_stays_direct_and_requires_text_generation(self) -> None:
        decision = self.engine.decide("Bonjour")
        self.assertIs(decision.mode, DecisionMode.DIRECT)
        self.assertEqual(
            decision.requirements.to_model_usage().required_capabilities,
            (ModelCapability.TEXT_GENERATION,),
        )

    def test_reasoning_request_selects_reasoning_requirements(self) -> None:
        decision = self.engine.decide("Analyse ce problème en profondeur et raisonne étape par étape.")
        self.assertIs(decision.mode, DecisionMode.PLAN)
        self.assertIs(decision.requirements.model_type, ModelType.REASONING)
        self.assertIn(ModelCapability.REASONING, decision.requirements.capabilities)

    def test_tool_request_declares_tool_use_requirement(self) -> None:
        decision = self.engine.decide("Utilise un outil pour rechercher cette information sur le web.")
        self.assertIn(ModelCapability.TOOL_USE, decision.requirements.capabilities)

    def test_word_matching_does_not_misclassify_rapid_as_an_api_request(self) -> None:
        decision = self.engine.decide("Le système est rapide.")
        self.assertNotIn(ModelCapability.TOOL_USE, decision.requirements.capabilities)

    def test_existing_task_capabilities_remain_generic(self) -> None:
        task = AgentTask(
            task_id="code",
            required_capabilities=("code_execution",),
            metadata={"model_capabilities": ["tool_use"]},
        )
        decision = self.engine.decide("Corrige ce code.", task=task)
        self.assertIn(ModelCapability.TOOL_USE, decision.requirements.capabilities)
        self.assertNotIn("code_execution", [item.value for item in decision.requirements.capabilities])


class Step4RoutingTests(unittest.TestCase):
    def _registry(self) -> ModelRegistry:
        registry = ModelRegistry()
        registry.register(
            Model(
                id="general",
                name="General",
                provider="test",
                model_id="general-v1",
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        registry.register(
            Model(
                id="reasoner",
                name="Reasoner",
                provider="test",
                model_id="reasoner-v1",
                model_type=ModelType.REASONING,
                capabilities=(ModelCapability.TEXT_GENERATION, ModelCapability.REASONING),
            )
        )
        return registry

    def test_router_selects_registered_model_from_requirements(self) -> None:
        registry = self._registry()
        decision = DecisionEngine().decide("Raisonne en profondeur sur ce problème.")
        result = ModelRouter(registry).select(decision.requirements.to_model_usage().to_selection_request())
        self.assertEqual(result.model.id, "reasoner")
        self.assertEqual(result.model.model_id, "reasoner-v1")

    def test_orchestrator_automatically_routes_when_no_model_is_explicit(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, model_registry=self._registry())  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")

        asyncio.run(orchestrator.run(OrchestrationRequest(message="Bonjour", agent_id="agent-1")))

        self.assertEqual(len(runtime.calls), 1)
        self.assertEqual(runtime.calls[0]["model"], "general-v1")

    def test_explicit_model_must_satisfy_inferred_request_capabilities(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, model_registry=self._registry())  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")
        request = OrchestrationRequest(
            message="Raisonne en profondeur sur ce problème.",
            planning=False,
            agent_id="agent-1",
            model_usage=ModelUsageRequest(
                model_id="general",
                model_type=ModelType.LLM,
                required_capabilities=(ModelCapability.TEXT_GENERATION,),
            ),
        )
        with self.assertRaises(LookupError):
            asyncio.run(orchestrator.run(request))
        self.assertEqual(runtime.calls, [])

    def test_explicit_model_keeps_precedence_over_automatic_selection(self) -> None:
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, model_registry=self._registry())  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")
        asyncio.run(orchestrator.run(
            OrchestrationRequest(message="Bonjour", model="explicit-model", agent_id="agent-1")
        ))
        self.assertEqual(runtime.calls[0]["model"], "explicit-model")

    def test_selected_model_can_override_hermes_provider_endpoint_and_api_mode(self) -> None:
        registry = ModelRegistry()
        registry.register(
            Model(
                id="private-endpoint",
                name="Private endpoint",
                provider="custom",
                model_id="my-model-v2",
                capabilities=(ModelCapability.TEXT_GENERATION,),
                configuration={
                    "provider_configuration": {
                        "hermes_provider": "openai-api",
                        "base_url": "http://127.0.0.1:1234/v1",
                        "api_mode": "chat_completions",
                    }
                },
            )
        )
        runtime = FakeRuntime()
        orchestrator = JarvisOrchestrator(runtime, model_registry=registry)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")
        asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Bonjour",
                    agent_id="agent-1",
                    model_usage=ModelUsageRequest(
                        model_id="private-endpoint",
                        required_capabilities=(ModelCapability.TEXT_GENERATION,),
                    ),
                )
            )
        )
        self.assertEqual(runtime.calls[0]["model"], "my-model-v2")
        self.assertEqual(runtime.calls[0]["provider"], "openai-api")
        self.assertEqual(runtime.calls[0]["base_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(runtime.calls[0]["api_mode"], "chat_completions")


if __name__ == "__main__":
    unittest.main()
