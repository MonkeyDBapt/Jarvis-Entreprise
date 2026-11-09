from __future__ import annotations

import unittest

from jarvis.core import (
    Agent,
    AgentLifecycleManager,
    AgentRegistry,
    Capability,
    CapabilityAssignmentManager,
    CapabilityBroker,
    CapabilityExecutor,
    CapabilityRegistry,
    CapabilityStatus,
    ResourceCatalog,
    ResourceDescriptor,
    ResourceKind,
    Organization,
    OrganizationManager,
    Pole,
    Team,
    SecurityController,
)


class CapabilityBrokerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agents = AgentRegistry()
        self.agent = Agent("agent-a", "Agent A")
        self.other_agent = Agent("agent-b", "Agent B")
        self.agents.register(self.agent)
        self.agents.register(self.other_agent)

        self.lifecycle = AgentLifecycleManager(self.agents)
        for agent_id in ("agent-a", "agent-b"):
            self.lifecycle.register(agent_id)
            self.lifecycle.activate(agent_id)

        self.capabilities = CapabilityRegistry()
        self.capabilities.register(
            Capability(
                "text.summarize",
                "Summarize text",
                risk_level="low",
                permission_action="execute",
                permission_resource="capability:text.summarize",
            )
        )
        self.assignment = CapabilityAssignmentManager(self.agents, self.capabilities)
        self.executor = CapabilityExecutor(self.agents, self.capabilities, self.assignment)
        self.security = SecurityController()
        self.organization = OrganizationManager(Organization("org", "Organization"))
        team = Team("team-a", "Team A")
        team.add_agent(self.agent)
        team.add_agent(self.other_agent)
        pole = Pole("engineering", "Engineering")
        pole.add_team(team)
        self.organization.add_pole(pole)
        self.broker = CapabilityBroker(
            self.agents,
            self.lifecycle,
            self.capabilities,
            self.assignment,
            self.executor,
            self.security,
            organization=self.organization,
        )

    def test_discovery_distinguishes_declared_from_executable(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value.upper())

        declared = self.broker.discover()
        self.assertEqual(declared[0].status, CapabilityStatus.DECLARED)

        self.assignment.assign("agent-a", "text.summarize")
        self.security.allow("agent-a", "execute", "capability:text.summarize")
        discovered = self.broker.discover(agent_ids=("agent-a",), subject_id="agent-a")
        self.assertEqual(discovered[0].status, CapabilityStatus.AVAILABLE)

    def test_resolution_selects_existing_team_member_without_mutation(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value)
        self.assignment.assign("agent-b", "text.summarize")
        self.security.allow("agent-b", "execute", "capability:text.summarize")

        result = self.broker.resolve(
            agent_ids=("agent-a", "agent-b"),
            subject_id="agent-b",
            required_capabilities=("text.summarize",),
        )

        self.assertTrue(result.satisfied)
        self.assertEqual(result.allocations[0].agent_id, "agent-b")
        self.assertEqual(self.assignment.list_agent_capabilities("agent-a"), [])
        self.assertEqual(self.assignment.list_agent_capabilities("agent-b"), ["text.summarize"])

    def test_team_resolution_uses_real_organization_membership(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value)
        self.assignment.assign("agent-b", "text.summarize")
        self.security.allow("agent-b", "execute", "capability:text.summarize")

        result = self.broker.resolve_for_team(
            team_id="team-a",
            pole_id="engineering",
            subject_id="agent-b",
            required_capabilities=("text.summarize",),
        )

        self.assertTrue(result.satisfied)
        self.assertEqual(result.allocations[0].agent_id, "agent-b")

    def test_explicit_team_assignment_distributes_without_permission_escalation(self) -> None:
        self.broker.assign_to_team(
            team_id="team-a",
            pole_id="engineering",
            capability_ids=("text.summarize",),
        )

        self.assertTrue(self.assignment.has_capability("agent-a", "text.summarize"))
        self.assertTrue(self.assignment.has_capability("agent-b", "text.summarize"))
        self.assertFalse(
            self.security.is_allowed("agent-a", "execute", "capability:text.summarize")
        )
        self.assertFalse(
            self.security.is_allowed("agent-b", "execute", "capability:text.summarize")
        )

    def test_missing_required_capability_is_not_assigned_automatically(self) -> None:
        result = self.broker.resolve(
            agent_ids=("agent-a",),
            subject_id="agent-a",
            required_capabilities=("text.summarize",),
        )

        self.assertFalse(result.satisfied)
        self.assertEqual(result.missing_required, ("text.summarize",))
        self.assertEqual(self.assignment.list_agent_capabilities("agent-a"), [])

    def test_explicit_assignment_does_not_grant_permission(self) -> None:
        self.broker.assign(
            agent_ids=("agent-a", "agent-b"),
            capability_ids=("text.summarize",),
        )

        self.assertTrue(self.assignment.has_capability("agent-a", "text.summarize"))
        self.assertTrue(self.assignment.has_capability("agent-b", "text.summarize"))
        self.assertFalse(
            self.security.is_allowed("agent-a", "execute", "capability:text.summarize")
        )
        self.assertFalse(
            self.security.is_allowed("agent-b", "execute", "capability:text.summarize")
        )

    def test_execution_requires_assignment_and_explicit_permission(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value.upper())
        self.assignment.assign("agent-a", "text.summarize")

        with self.assertRaises(PermissionError):
            self.broker.execute(
                subject_id="agent-a",
                agent_id="agent-a",
                capability_id="text.summarize",
                payload="hello",
            )

        self.security.allow("agent-a", "execute", "capability:text.summarize")
        self.assertEqual(
            self.broker.execute(
                subject_id="agent-a",
                agent_id="agent-a",
                capability_id="text.summarize",
                payload="hello",
            ),
            "HELLO",
        )

    def test_inactive_agent_is_rejected(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value)
        self.assignment.assign("agent-a", "text.summarize")
        self.security.allow("agent-a", "execute", "capability:text.summarize")
        self.lifecycle.deactivate("agent-a")

        self.assertFalse(
            self.broker.can_execute(
                subject_id="agent-a",
                agent_id="agent-a",
                capability_id="text.summarize",
            )
        )

    def test_disabled_catalog_resource_is_unavailable(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value)
        self.assignment.assign("agent-a", "text.summarize")
        self.security.allow("agent-a", "execute", "capability:text.summarize")
        self.broker.resource_catalog = ResourceCatalog(
            [ResourceDescriptor(
                "capability/text.summarize",
                ResourceKind.CAPABILITY,
                "Summarize text",
                enabled=False,
            )]
        )

        candidate = self.broker.discover(
            agent_ids=("agent-a",), subject_id="agent-a"
        )[0]
        self.assertEqual(candidate.status, CapabilityStatus.DISABLED)

    def test_failed_availability_probe_blocks_resolution_and_execution(self) -> None:
        self.executor.register_handler("text.summarize", lambda value: value)
        self.assignment.assign("agent-a", "text.summarize")
        self.security.allow("agent-a", "execute", "capability:text.summarize")
        self.broker.register_availability_probe("text.summarize", lambda: False)

        candidate = self.broker.discover(
            agent_ids=("agent-a",), subject_id="agent-a"
        )[0]
        self.assertEqual(candidate.status, CapabilityStatus.UNAVAILABLE)
        with self.assertRaises(LookupError):
            self.broker.execute(
                subject_id="agent-a",
                agent_id="agent-a",
                capability_id="text.summarize",
            )

    def test_incompatible_capability_is_not_selected(self) -> None:
        candidate = self.broker.discover(
            compatible_capabilities=("other.capability",)
        )[0]
        self.assertEqual(candidate.status, CapabilityStatus.INCOMPATIBLE)

    def test_missing_handler_is_not_reported_as_available(self) -> None:
        self.assignment.assign("agent-a", "text.summarize")
        self.security.allow("agent-a", "execute", "capability:text.summarize")

        candidate = self.broker.discover(
            agent_ids=("agent-a",), subject_id="agent-a"
        )[0]
        self.assertEqual(candidate.status, CapabilityStatus.MISSING_HANDLER)


if __name__ == "__main__":
    unittest.main()
