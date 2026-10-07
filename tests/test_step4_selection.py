"""Focused Step 4 tests for automatic resource selection."""

from __future__ import annotations

import unittest

from jarvis.agents import AgentTask
from jarvis.intelligence import Model, ModelCapability, ModelRegistry, ModelRouter, ModelType
from jarvis.orchestrator import DecisionEngine, DecisionMode, JarvisOrchestrator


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
    def test_router_selects_registered_model_from_requirements(self) -> None:
        registry = ModelRegistry()
        registry.register(
            Model(
                id="general",
                name="General",
                provider="test",
                model_id="general-v1",
                model_type=ModelType.LLM,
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
                capabilities=(
                    ModelCapability.TEXT_GENERATION,
                    ModelCapability.REASONING,
                ),
            )
        )

        decision = DecisionEngine().decide("Raisonne en profondeur sur ce problème.")
        result = ModelRouter(registry).select(decision.requirements.to_model_usage().to_selection_request())

        self.assertEqual(result.model.id, "reasoner")
        self.assertEqual(result.model.model_id, "reasoner-v1")

    def test_orchestrator_uses_existing_router_for_automatic_resolution(self) -> None:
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
        orchestrator = JarvisOrchestrator.__new__(JarvisOrchestrator)
        orchestrator.model_router = ModelRouter(registry)

        request = type("Request", (), {
            "model": "",
            "model_usage": None,
            "model_controls": None,
        })()
        decision = DecisionEngine().decide("Bonjour")
        request.model_usage = decision.requirements.to_model_usage()

        self.assertEqual(
            orchestrator.resolve_model(request, type("Agent", (), {"configuration": {}})()),
            "general-v1",
        )


if __name__ == "__main__":
    unittest.main()
