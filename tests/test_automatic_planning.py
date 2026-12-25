from __future__ import annotations

import unittest

from jarvis.orchestrator import DecisionEngine, DecisionMode, JarvisOrchestrator, OrchestrationRequest
from jarvis.pipeline import register_declared_agents


class _CountingRuntime:
    def __init__(self, light: bool) -> None:
        self.light_profile = light
        self.calls = 0

    def chat(self, message: str, **_: object) -> str:
        self.calls += 1
        return "réponse"


class DecisionTests(unittest.TestCase):
    def test_a_single_word_never_triggers_a_plan(self) -> None:
        engine = DecisionEngine()
        for message in (
            "Quel est ton plan pour ce soir ?",
            "Explique le processus de photosynthèse",
            "Quelles sont les étapes du deuil ?",
            "Je suis allé au marché puis au cinéma",
            "Who was the first president?",
            "Tu peux résumer puis traduire ce texte ?",
        ):
            self.assertIs(engine.decide(message).mode, DecisionMode.DIRECT, message)

    def test_orders_to_plan_or_chained_actions_trigger_a_plan(self) -> None:
        engine = DecisionEngine()
        for message in (
            "Planifie le lancement du site",
            "Découpez ce projet en étapes",
            "Résume ce texte, ensuite traduis-le",
            "Analysez le fichier puis vérifiez le résultat",
            "Read the file then summarize it",
        ):
            self.assertIs(engine.decide(message).mode, DecisionMode.PLAN, message)


class AutomaticPlanningTests(unittest.IsolatedAsyncioTestCase):
    async def _calls(self, message: str, *, light: bool = False, planning: bool | None = None) -> int:
        runtime = _CountingRuntime(light)
        orchestrator = JarvisOrchestrator(runtime)
        register_declared_agents(orchestrator)
        await orchestrator.run(OrchestrationRequest(message=message, planning=planning))
        return runtime.calls

    async def test_simple_question_costs_one_call(self) -> None:
        self.assertEqual(await self._calls("Quel est ton plan pour ce soir ?"), 1)

    async def test_light_profile_plans_only_on_explicit_request(self) -> None:
        order = "Analyse ce texte puis vérifie le résultat"
        self.assertGreater(await self._calls(order), 1)
        self.assertEqual(await self._calls(order, light=True), 1)
        self.assertGreater(await self._calls(order, light=True, planning=True), 1)


if __name__ == "__main__":
    unittest.main()
