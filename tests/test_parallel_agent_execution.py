from __future__ import annotations

import asyncio
import threading
import time
import unittest

from jarvis.agents import AgentTask
from jarvis.core import Agent
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest


class ConcurrentFakeRuntime:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.calls: list[str] = []

    def chat(self, message: str, **kwargs: object) -> str:
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.calls.append(message)
        try:
            time.sleep(0.06)
            return f"completed:{message}"
        finally:
            with self.lock:
                self.active -= 1


def make_orchestrator(runtime: ConcurrentFakeRuntime) -> JarvisOrchestrator:
    orchestrator = JarvisOrchestrator(runtime)  # type: ignore[arg-type]
    orchestrator.register_agent(
        Agent(id="agent-general", name="General agent", role="assistant")
    )
    orchestrator.lifecycle.activate("agent-general")
    return orchestrator


def make_task(*, parallel: bool, max_parallel_steps: int = 3) -> AgentTask:
    return AgentTask(
        task_id="team-task",
        metadata={
            "parallel": parallel,
            "max_parallel_steps": max_parallel_steps,
            "steps": [
                {"id": "step-a", "objective": "A", "prompt": "PROMPT_A"},
                {"id": "step-b", "objective": "B", "prompt": "PROMPT_B"},
                {"id": "step-c", "objective": "C", "prompt": "PROMPT_C"},
            ],
        },
    )


class BoundedParallelAgentExecutionTests(unittest.TestCase):
    def test_parallel_execution_is_opt_in_and_respects_limit(self) -> None:
        runtime = ConcurrentFakeRuntime()
        orchestrator = make_orchestrator(runtime)

        result = asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Exécute les étapes",
                    planning=True,
                    agent_id="agent-general",
                    task=make_task(parallel=True, max_parallel_steps=2),
                )
            )
        )

        self.assertGreaterEqual(runtime.max_active, 2)
        self.assertLessEqual(runtime.max_active, 2)
        self.assertIn("[step-a]", result)
        self.assertIn("[step-b]", result)
        self.assertIn("[step-c]", result)

    def test_serial_execution_remains_the_default(self) -> None:
        runtime = ConcurrentFakeRuntime()
        orchestrator = make_orchestrator(runtime)

        asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Exécute les étapes",
                    planning=True,
                    agent_id="agent-general",
                    task=make_task(parallel=False),
                )
            )
        )

        self.assertEqual(runtime.max_active, 1)

    def test_invalid_parallel_limit_fails_closed(self) -> None:
        runtime = ConcurrentFakeRuntime()
        orchestrator = make_orchestrator(runtime)
        task = make_task(parallel=True, max_parallel_steps=9)

        with self.assertRaisesRegex(ValueError, "compris entre 2 et 4"):
            asyncio.run(
                orchestrator.run(
                    OrchestrationRequest(
                        message="Exécute les étapes",
                        planning=True,
                        agent_id="agent-general",
                        task=task,
                    )
                )
            )

        self.assertEqual(runtime.calls, [])

    def test_dependent_step_receives_prior_results_before_execution(self) -> None:
        runtime = ConcurrentFakeRuntime()
        orchestrator = make_orchestrator(runtime)
        task = AgentTask(
            task_id="dependency-task",
            metadata={
                "parallel": True,
                "max_parallel_steps": 3,
                "steps": [
                    {"id": "first", "objective": "First", "prompt": "FIRST_PROMPT"},
                    {
                        "id": "second",
                        "objective": "Second",
                        "prompt": "SECOND_PROMPT",
                        "depends_on": ["first"],
                    },
                ],
            },
        )

        result = asyncio.run(
            orchestrator.run(
                OrchestrationRequest(
                    message="Exécute les étapes",
                    planning=True,
                    agent_id="agent-general",
                    task=task,
                )
            )
        )

        second_call = next(call for call in runtime.calls if "SECOND_PROMPT" in call)
        self.assertIn("<jarvis_prior_step_results>", second_call)
        self.assertIn("[first]", second_call)
        self.assertIn("[second]", result)


if __name__ == "__main__":
    unittest.main()
