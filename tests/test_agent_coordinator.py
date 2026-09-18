from __future__ import annotations

import unittest

from jarvis.agents import AgentCoordinator, AgentTask
from jarvis.core import (
    Agent,
    AgentAssignmentManager,
    AgentLifecycleManager,
    AgentRegistry,
    Organization,
    OrganizationManager,
    Pole,
    Team,
)


class AgentCoordinatorTests(unittest.TestCase):
    def setUp(self) -> None:
        registry = AgentRegistry()
        organization = OrganizationManager(Organization("jarvis", "JARVIS Enterprise"))
        organization.add_pole(Pole("ops", "Operations"))
        organization.add_team("ops", Team("general", "General"))
        organization.add_team("ops", Team("research", "Research"))

        registry.register(
            Agent(
                id="general-agent",
                name="General Agent",
                role="assistant",
                capabilities=["response", "calculator"],
            )
        )
        registry.register(
            Agent(
                id="research-agent",
                name="Research Agent",
                role="assistant",
                capabilities=["response", "web.search", "analysis"],
            )
        )
        organization.get_team("ops", "general").add_agent(registry.get("general-agent"))
        organization.get_team("ops", "research").add_agent(registry.get("research-agent"))

        lifecycle = AgentLifecycleManager(registry)
        lifecycle.register("general-agent")
        lifecycle.register("research-agent")
        lifecycle.activate("general-agent")
        lifecycle.activate("research-agent")

        assignment = AgentAssignmentManager(registry, organization)
        self.coordinator = AgentCoordinator(assignment, lifecycle)

    def test_required_capabilities_filter_candidates(self) -> None:
        selected = self.coordinator.coordinate(
            AgentTask(
                "research-1",
                required_capabilities=("web.search",),
            )
        )
        self.assertEqual(selected.id, "research-agent")

    def test_preferred_capabilities_rank_matching_agents(self) -> None:
        selected = self.coordinator.coordinate(
            AgentTask(
                "mixed-1",
                required_capabilities=("response",),
                preferred_capabilities=("analysis",),
            )
        )
        self.assertEqual(selected.id, "research-agent")

    def test_team_scope_is_respected(self) -> None:
        selected = self.coordinator.coordinate(
            AgentTask(
                "general-1",
                required_capabilities=("response",),
                team_id="general",
            )
        )
        self.assertEqual(selected.id, "general-agent")

    def test_no_active_agent_fails_cleanly(self) -> None:
        with self.assertRaises(LookupError):
            self.coordinator.coordinate(
                AgentTask(
                    "missing-1",
                    required_capabilities=("nonexistent",),
                )
            )


if __name__ == "__main__":
    unittest.main()
