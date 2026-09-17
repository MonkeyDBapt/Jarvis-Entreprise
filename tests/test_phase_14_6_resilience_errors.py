"""System-level validation for Phase 14.6: resilience and error handling."""

from __future__ import annotations

import asyncio
import unittest

from jarvis.core import Agent
from jarvis.orchestrator import JarvisOrchestrator, OrchestrationRequest
from jarvis.resilience import (
    AnomalySeverity,
    DegradationAction,
    DegradationLevel,
    ErrorAction,
    OrchestratorResilience,
    RecoveryAction,
)


class FailingRuntime:
    def __init__(self) -> None:
        self.calls = 0

    def chat(self, message: str, **kwargs: object) -> str:
        self.calls += 1
        raise RuntimeError("simulated runtime failure")


class Phase146ResilienceErrorsTests(unittest.TestCase):
    def _orchestrator(self, runtime: FailingRuntime) -> JarvisOrchestrator:
        orchestrator = JarvisOrchestrator(runtime)  # type: ignore[arg-type]
        orchestrator.register_agent(Agent(id="agent-146", name="Resilience Test Agent", role="test"))
        orchestrator.lifecycle.activate("agent-146")
        return orchestrator

    def test_transient_failure_is_detected_recovered_and_degraded(self) -> None:
        runtime = FailingRuntime()
        orchestrator = self._orchestrator(runtime)
        resilience = OrchestratorResilience()
        request = OrchestrationRequest(
            message="phase 14.6 transient failure",
            agent_id="agent-146",
            correlation_id="phase-14-6-transient",
        )

        with self.assertRaises(RuntimeError):
            asyncio.run(resilience.run(orchestrator, request))

        report = resilience.last_report
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(runtime.calls, 1)
        self.assertEqual(report.anomaly.severity, AnomalySeverity.MEDIUM)
        self.assertEqual(report.handling.action, ErrorAction.RETRY)
        self.assertEqual(report.recovery.action, RecoveryAction.RETRY)
        self.assertEqual(report.degradation.action, DegradationAction.REDUCE)
        self.assertEqual(report.degradation.level, DegradationLevel.DEGRADED)
        self.assertEqual(report.anomaly.correlation_id, "phase-14-6-transient")

    def test_critical_failure_halts_and_requires_supervision(self) -> None:
        resilience = OrchestratorResilience()
        report = resilience.classify_failure(
            RuntimeError("phase 14.6 critical failure"),
            severity=AnomalySeverity.CRITICAL,
            correlation_id="phase-14-6-critical",
        )

        self.assertEqual(report.handling.action, ErrorAction.HALT)
        self.assertEqual(report.recovery.action, RecoveryAction.HALT)
        self.assertTrue(report.recovery.requires_supervision)
        self.assertEqual(report.degradation.action, DegradationAction.HALT)
        self.assertEqual(report.degradation.level, DegradationLevel.HALTED)
        self.assertTrue(report.degradation.requires_supervision)

    def test_failure_boundary_does_not_mutate_agent_lifecycle(self) -> None:
        runtime = FailingRuntime()
        orchestrator = self._orchestrator(runtime)
        resilience = OrchestratorResilience()

        with self.assertRaises(RuntimeError):
            asyncio.run(
                resilience.run(
                    orchestrator,
                    OrchestrationRequest(
                        message="must fail safely",
                        agent_id="agent-146",
                        correlation_id="phase-14-6-boundary",
                    ),
                )
            )

        self.assertEqual(orchestrator.lifecycle.get_state("agent-146").value, "active")
        self.assertEqual(runtime.calls, 1)


if __name__ == "__main__":
    unittest.main()
