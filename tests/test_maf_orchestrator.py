"""Tests for the JARVIS orchestration boundary."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from unittest.mock import patch

from jarvis.core import Agent
from jarvis.integrations import build_tool_environment
from jarvis.intelligence import (
    Model,
    ModelCapability,
    ModelControlConstraints,
    ModelRegistry,
    ModelType,
    ModelUsageRequest,
    ModelUsageStrategy,
)
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.personality import PersonalityProfile


class FakeHermes:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls.append({"message": message, **kwargs})
        return f"Hermes: {message}"


class MafOrchestratorTests(unittest.TestCase):
    def _orchestrator(self) -> tuple[JarvisOrchestrator, FakeHermes]:
        hermes = FakeHermes()
        orchestrator = JarvisOrchestrator(hermes)  # type: ignore[arg-type]
        orchestrator.register_agent(
            Agent(id="agent-1", name="Test Agent", role="test", configuration={"model": "agent-model"})
        )
        orchestrator.lifecycle.activate("agent-1")
        return orchestrator, hermes

    def test_request_is_routed_through_maf_to_active_agent(self) -> None:
        orchestrator, hermes = self._orchestrator()
        request = OrchestrationRequest(
            message="test MAF",
            model="test-model",
            session_id="session-1",
            task_id="task-1",
            max_iterations=7,
            timeout=12.5,
            agent_id="agent-1",
        )

        result = asyncio.run(orchestrator.run(request))

        self.assertTrue(result.startswith("Hermes: <jarvis_identity_policy>"))
        self.assertIn("<jarvis_user_message>\ntest MAF\n</jarvis_user_message>", result)
        self.assertEqual(len(hermes.calls), 1)
        self.assertEqual(hermes.calls[0]["model"], "test-model")
        self.assertEqual(hermes.calls[0]["session_id"], "session-1")
        self.assertEqual(hermes.calls[0]["task_id"], "task-1")
        self.assertEqual(hermes.calls[0]["max_iterations"], 7)
        self.assertEqual(hermes.calls[0]["timeout"], 12.5)

    def test_planner_capability_discovery_uses_capability_broker(self) -> None:
        orchestrator, _ = self._orchestrator()
        with tempfile.TemporaryDirectory() as root:
            environment = build_tool_environment(
                filesystem_root=root,
                security_controller=orchestrator.security_controller,
            )
            orchestrator.register_tool_environment(environment)

            with (
                patch.object(
                    orchestrator.capability_broker,
                    "can_execute",
                    wraps=orchestrator.capability_broker.can_execute,
                ) as broker_check,
                patch.object(
                    orchestrator.security_executor,
                    "can_execute",
                    side_effect=AssertionError("planner bypassed CapabilityBroker"),
                ),
            ):
                asyncio.run(orchestrator.run(OrchestrationRequest(
                    message="Plan a simple task",
                    agent_id="agent-1",
                    planning=True,
                )))

            self.assertGreater(broker_check.call_count, 0)

    def test_personality_preferences_are_preserved_for_planned_steps(self) -> None:
        orchestrator, hermes = self._orchestrator()
        profile = PersonalityProfile(
            language="English",
            tone="pédagogique, progressif et explicite",
            detail_level="détaillé",
        )
        request = OrchestrationRequest(
            message="Explique ceci en plusieurs étapes.",
            agent_id="agent-1",
            planning=True,
            personality_profile=profile,
        )

        asyncio.run(orchestrator.run(request))

        self.assertGreaterEqual(len(hermes.calls), 2)
        execution_message = str(hermes.calls[-1]["message"])
        self.assertIn("Langue par défaut : English.", execution_message)
        self.assertIn("Niveau de détail : détaillé.", execution_message)

    def test_custom_agent_profile_and_model_reach_hermes(self) -> None:
        orchestrator, hermes = self._orchestrator()
        custom_agent = Agent(
            id="custom/researcher",
            name="Researcher",
            role="research assistant",
            description="Summarize supplied sources and state uncertainty.",
            capabilities=["research.summarize"],
            configuration={"model": "custom-research-model"},
        )
        orchestrator.register_agent(custom_agent)
        orchestrator.lifecycle.activate(custom_agent.id)

        asyncio.run(orchestrator.run(OrchestrationRequest(
            message="Analyse ces sources",
            agent_id="custom/researcher",
            planning=False,
        )))

        self.assertEqual(hermes.calls[0]["model"], "custom-research-model")
        message = str(hermes.calls[0]["message"])
        self.assertIn("<jarvis_custom_agent_profile>", message)
        self.assertIn("Rôle : research assistant", message)
        self.assertIn("Description : Summarize supplied sources and state uncertainty.", message)
        self.assertIn("Capacités déclarées : research.summarize", message)
        self.assertIn("métadonnées, pas des permissions", message)

    def test_custom_agent_model_precedes_automatic_model_routing(self) -> None:
        hermes = FakeHermes()
        models = ModelRegistry()
        models.register(Model(
            id="auto-model",
            name="Automatic model",
            provider="test-provider",
            model_id="automatic-model-v1",
            capabilities=(ModelCapability.TEXT_GENERATION,),
        ))
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(
            id="custom/researcher",
            name="Researcher",
            role="research assistant",
            configuration={"model": "custom-research-model"},
        ))
        orchestrator.lifecycle.activate("custom/researcher")

        asyncio.run(orchestrator.run(OrchestrationRequest(
            message="Analyse",
            agent_id="custom/researcher",
            planning=False,
        )))

        self.assertEqual(hermes.calls[0]["model"], "custom-research-model")

    def test_agent_configuration_provides_default_model(self) -> None:
        orchestrator, hermes = self._orchestrator()
        request = OrchestrationRequest(message="use configured model", agent_id="agent-1")

        asyncio.run(orchestrator.run(request))

        self.assertEqual(hermes.calls[0]["model"], "agent-model")

    def test_model_intelligence_is_resolved_before_maf_execution(self) -> None:
        hermes = FakeHermes()
        models = ModelRegistry()
        models.register(
            Model(
                id="quality-model",
                name="Quality model",
                provider="test-provider",
                model_id="provider-quality-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")

        request = OrchestrationRequest(
            message="route through intelligence",
            agent_id="agent-1",
            model_usage=ModelUsageRequest(strategy=ModelUsageStrategy.QUALITY),
        )

        asyncio.run(orchestrator.run(request))

        self.assertEqual(hermes.calls[0]["model"], "provider-quality-v1")

    def test_model_controls_are_applied_before_execution(self) -> None:
        hermes = FakeHermes()
        models = ModelRegistry()
        models.register(
            Model(
                id="blocked-model",
                name="Blocked model",
                provider="blocked-provider",
                model_id="provider-blocked-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-1")

        request = OrchestrationRequest(
            message="must be rejected",
            agent_id="agent-1",
            model_usage=ModelUsageRequest(strategy=ModelUsageStrategy.BALANCED),
            model_controls=ModelControlConstraints(allowed_providers=("allowed-provider",)),
        )

        with self.assertRaises(LookupError):
            asyncio.run(orchestrator.run(request))
        self.assertEqual(hermes.calls, [])

    def test_inactive_agent_cannot_be_executed(self) -> None:
        hermes = FakeHermes()
        orchestrator = JarvisOrchestrator(hermes)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent"))

        with self.assertRaises(ValueError):
            asyncio.run(
                orchestrator.run(
                    OrchestrationRequest(message="must not run", agent_id="agent-1")
                )
            )
        self.assertEqual(hermes.calls, [])


    def test_resource_fallback_reselects_after_execution_failure(self) -> None:
        class FallbackHermes:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def chat(self, message: str, **kwargs: object) -> str:
                model = str(kwargs.get("model", ""))
                self.calls.append(model)
                if model == "provider-failing-v1":
                    raise RuntimeError("provider unavailable")
                return f"success:{model}"

        hermes = FallbackHermes()
        models = ModelRegistry()
        models.register(
            Model(
                id="failing-model",
                name="Failing model",
                provider="provider-a",
                model_id="provider-failing-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        models.register(
            Model(
                id="fallback-model",
                name="Fallback model",
                provider="provider-b",
                model_id="provider-fallback-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent"))
        orchestrator.lifecycle.activate("agent-1")

        result = asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="fallback",
                    agent_id="agent-1",
                    model_usage=ModelUsageRequest(strategy=ModelUsageStrategy.BALANCED),
                    max_resource_attempts=2,
                )
            )
        )

        self.assertEqual(result, "success:provider-fallback-v1")
        self.assertEqual(hermes.calls, ["provider-failing-v1", "provider-fallback-v1"])

    def test_resource_fallback_is_bounded_when_all_models_fail(self) -> None:
        class AlwaysFailHermes:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def chat(self, message: str, **kwargs: object) -> str:
                model = str(kwargs.get("model", ""))
                self.calls.append(model)
                raise RuntimeError(f"failure:{model}")

        hermes = AlwaysFailHermes()
        models = ModelRegistry()
        for index in (1, 2):
            models.register(
                Model(
                    id=f"model-{index}",
                    name=f"Model {index}",
                    provider=f"provider-{index}",
                    model_id=f"provider-model-{index}",
                    model_type=ModelType.LLM,
                    capabilities=(ModelCapability.TEXT_GENERATION,),
                )
            )
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent"))
        orchestrator.lifecycle.activate("agent-1")

        with self.assertRaises(RuntimeError) as raised:
            asyncio.run(
                orchestrator.run(
                    OrchestrationRequest(
                        message="all fail",
                        agent_id="agent-1",
                        model_usage=ModelUsageRequest(strategy=ModelUsageStrategy.BALANCED),
                        max_resource_attempts=2,
                    )
                )
            )

        self.assertIn("Toutes les ressources compatibles", str(raised.exception))
        self.assertEqual(hermes.calls, ["provider-model-1", "provider-model-2"])

    def test_explicit_model_does_not_switch_resource_after_failure(self) -> None:
        class FailingHermes:
            def __init__(self) -> None:
                self.calls = 0

            def chat(self, message: str, **kwargs: object) -> str:
                self.calls += 1
                raise RuntimeError("explicit model failure")

        hermes = FailingHermes()
        models = ModelRegistry()
        models.register(
            Model(
                id="explicit-model",
                name="Explicit model",
                provider="provider",
                model_id="provider-explicit-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        models.register(
            Model(
                id="other-model",
                name="Other model",
                provider="provider",
                model_id="provider-other-v1",
                model_type=ModelType.LLM,
                capabilities=(ModelCapability.TEXT_GENERATION,),
            )
        )
        orchestrator = JarvisOrchestrator(hermes, model_registry=models)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-1", name="Test Agent"))
        orchestrator.lifecycle.activate("agent-1")

        with self.assertRaises(RuntimeError):
            asyncio.run(
                orchestrator.run(
                    OrchestrationRequest(
                        message="explicit",
                        agent_id="agent-1",
                        model_usage=ModelUsageRequest(
                            strategy=ModelUsageStrategy.BALANCED,
                            model_id="explicit-model",
                        ),
                        max_resource_attempts=2,
                    )
                )
            )

        self.assertEqual(hermes.calls, 1)


if __name__ == "__main__":
    unittest.main()
