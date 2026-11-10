from __future__ import annotations

import unittest

from jarvis.capabilities import BUILTIN_CAPABILITIES, BUILTIN_HANDLERS, execute_calculator, execute_time_now
from jarvis.agents import create_first_operational_agent
from jarvis.core import Agent, AgentRegistry, Capability, CapabilityAssignmentManager, CapabilityExecutor, CapabilityRegistry
from jarvis.orchestrator import JarvisOrchestrator


class CapabilityBlockTests(unittest.TestCase):
    def test_builtin_catalog_is_low_risk_and_has_handlers(self) -> None:
        ids = {capability.id for capability in BUILTIN_CAPABILITIES}
        self.assertEqual(ids, {"response", "calculator", "time_now", "unit_convert"})
        self.assertTrue(all(capability.risk_level == "low" for capability in BUILTIN_CAPABILITIES))
        self.assertEqual(ids, set(BUILTIN_HANDLERS))

    def test_calculator_accepts_arithmetic_and_rejects_code(self) -> None:
        self.assertEqual(execute_calculator("2 + 3 * 4"), 14)
        self.assertEqual(execute_calculator("(10 - 4) / 2"), 3)
        with self.assertRaises(ValueError):
            execute_calculator("__import__('os').system('echo unsafe')")
        with self.assertRaises(ValueError):
            execute_calculator("open('secret.txt').read()")

    def test_time_now_returns_utc_iso8601(self) -> None:
        value = execute_time_now()
        self.assertTrue(value.endswith("+00:00"))
        self.assertIn("T", value)

    def test_capability_executor_still_fails_closed(self) -> None:
        agents = AgentRegistry()
        capabilities = CapabilityRegistry()
        assignment = CapabilityAssignmentManager(agents, capabilities)
        executor = CapabilityExecutor(agents, capabilities, assignment)
        agent = Agent(id="a", name="A", role="test")
        capability = Capability(id="calculator", name="Calculator")
        agents.register(agent)
        capabilities.register(capability)
        with self.assertRaises(PermissionError):
            executor.execute(agent.id, capability.id, "2+2")

    def test_operational_agent_prepares_capabilities_without_implicit_permissions(self) -> None:
        orchestrator = JarvisOrchestrator()
        operational = create_first_operational_agent(orchestrator)
        operational.prepare()

        self.assertTrue(
            orchestrator.can_execute_capability(
                operational.definition.id,
                operational.definition.id,
                "response",
            )
        )
        self.assertEqual(
            operational.execute_capability("hello", capability_id="response"),
            "hello",
        )

        self.assertFalse(
            orchestrator.can_execute_capability(
                operational.definition.id,
                operational.definition.id,
                "calculator",
            )
        )
        with self.assertRaises(PermissionError):
            operational.execute_capability("6 * 7", capability_id="calculator")

        orchestrator.security_controller.allow(
            operational.definition.id, "execute", "capability:calculator"
        )
        self.assertTrue(
            orchestrator.can_execute_capability(
                operational.definition.id,
                operational.definition.id,
                "calculator",
            )
        )
        self.assertEqual(
            operational.execute_capability("6 * 7", capability_id="calculator"),
            42,
        )


if __name__ == "__main__":
    unittest.main()
