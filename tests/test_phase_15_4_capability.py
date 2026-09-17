from __future__ import annotations

import unittest

from jarvis.capabilities import execute_response
from jarvis.core import (
    Agent,
    AgentRegistry,
    Capability,
    CapabilityAssignmentManager,
    CapabilityExecutor,
    CapabilityRegistry,
)


class FirstCapabilityTests(unittest.TestCase):
    def test_response_capability_executes_through_capability_executor(self) -> None:
        agent_registry = AgentRegistry()
        capability_registry = CapabilityRegistry()
        assignment = CapabilityAssignmentManager(agent_registry, capability_registry)
        executor = CapabilityExecutor(agent_registry, capability_registry, assignment)

        agent = Agent(
            id="capability-agent",
            name="Capability Agent",
            role="first capability execution",
        )
        capability = Capability(
            id="response",
            name="Response",
            description="First concrete JARVIS capability.",
        )

        agent_registry.register(agent)
        capability_registry.register(capability)
        assignment.assign(agent.id, capability.id)
        executor.register_handler(capability.id, execute_response)

        self.assertTrue(executor.can_execute(agent.id, capability.id))
        self.assertEqual(
            executor.execute(agent.id, capability.id, "capability executed"),
            "capability executed",
        )

    def test_response_capability_rejects_non_string_payload(self) -> None:
        with self.assertRaises(TypeError):
            execute_response(object())


if __name__ == "__main__":
    unittest.main()
