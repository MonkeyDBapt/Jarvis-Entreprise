from __future__ import annotations
import asyncio, unittest
from jarvis.core import Agent
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest

class PlanningRuntime:
    def __init__(self): self.calls=[]
    def chat(self, message: str, **kwargs):
        self.calls.append(message)
        if message.startswith("Return ONLY valid JSON"):
            return '{"analysis":"split","strategy":"model","steps":[{"id":"one","objective":"first","prompt":"first","verification_contains":["ok"]},{"id":"two","objective":"second","prompt":"second","verification_contains":["ok"]}]}'
        return "ok: " + message

class Block8Tests(unittest.TestCase):
    def test_planning_executes_and_verifies_each_step(self):
        runtime=PlanningRuntime(); orch=JarvisOrchestrator(runtime)
        orch.register_agent(Agent(id="a", name="A", role="assistant")); orch.lifecycle.activate("a")
        result=asyncio.run(orch.run(OrchestrationRequest(message="multi", agent_id="a", planning=True)))
        self.assertIn("<jarvis_user_message>\nsecond", result)
        self.assertIn("<jarvis_prior_step_results>", result)
        self.assertEqual(len(runtime.calls), 3)

    def test_planning_failure_stops_on_verification_error(self):
        class BadRuntime(PlanningRuntime):
            def chat(self, message: str, **kwargs):
                if message.startswith("Return ONLY valid JSON"): return '{"analysis":"x","strategy":"model","steps":[{"id":"one","objective":"x","prompt":"x","verification_contains":["MISSING"]}]}'
                return "ok"
        orch=JarvisOrchestrator(BadRuntime()); orch.register_agent(Agent(id="a", name="A", role="assistant")); orch.lifecycle.activate("a")
        with self.assertRaises(RuntimeError): asyncio.run(orch.run(OrchestrationRequest(message="x", agent_id="a", planning=True)))

if __name__ == "__main__": unittest.main()