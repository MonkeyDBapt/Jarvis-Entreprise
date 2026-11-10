"""Central broker for discovering and resolving executable capabilities.

The broker coordinates existing registries and execution boundaries. It is
not an authority for permissions and never grants permissions implicitly.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from .agent_lifecycle import AgentLifecycleManager
from .agent_registry import AgentRegistry
from .capability_assignment import CapabilityAssignmentManager
from .capability_execution import CapabilityExecutor
from .capability_registry import CapabilityRegistry
from .resource import ResourceCatalog
from .organization_manager import OrganizationManager
from .security import SecurityController, SecurityControlledExecutor


class CapabilityStatus(str, Enum):
    """Why a capability is, or is not, currently usable by an agent."""

    DECLARED = "declared"
    AVAILABLE = "available"
    NOT_FOUND = "not_found"
    INCOMPATIBLE = "incompatible"
    DISABLED = "disabled"
    UNAVAILABLE = "unavailable"
    AGENT_INACTIVE = "agent_inactive"
    NOT_ASSIGNED = "not_assigned"
    MISSING_HANDLER = "missing_handler"
    AUTHORIZATION_REQUIRED = "authorization_required"
    UNAUTHORIZED = "unauthorized"


@dataclass(frozen=True, slots=True)
class CapabilityCandidate:
    """Safe discovery result; contains metadata, never handler/configuration data."""

    capability_id: str
    agent_id: str | None
    name: str
    description: str
    risk_level: str
    status: CapabilityStatus
    reason: str

    @property
    def available(self) -> bool:
        return self.status is CapabilityStatus.AVAILABLE


@dataclass(frozen=True, slots=True)
class CapabilityAllocation:
    """A capability already assigned and usable by one agent in a mission/team."""

    capability_id: str
    agent_id: str


@dataclass(frozen=True, slots=True)
class CapabilityResolution:
    """Resolution result for a mission's required and preferred capabilities."""

    allocations: tuple[CapabilityAllocation, ...]
    missing_required: tuple[str, ...]
    rejected: tuple[CapabilityCandidate, ...]

    @property
    def satisfied(self) -> bool:
        return not self.missing_required


AvailabilityProbe = Callable[[], bool]


class CapabilityBroker:
    """Discover, validate, allocate and execute capabilities through existing controls.

    Assignment is explicit and separate from permission. Resolving a mission
    never creates assignments, activates agents, starts services or grants
    permissions. Every execution is re-authorized by SecurityControlledExecutor.
    """

    def __init__(
        self,
        agent_registry: AgentRegistry,
        lifecycle: AgentLifecycleManager,
        capability_registry: CapabilityRegistry,
        assignment: CapabilityAssignmentManager,
        executor: CapabilityExecutor,
        security: SecurityController,
        *,
        resource_catalog: ResourceCatalog | None = None,
        organization: OrganizationManager | None = None,
        security_executor: SecurityControlledExecutor | None = None,
    ) -> None:
        self.agent_registry = agent_registry
        self.lifecycle = lifecycle
        self.capability_registry = capability_registry
        self.assignment = assignment
        self.executor = executor
        self.security = security
        self.resource_catalog = resource_catalog
        self.organization = organization
        self.security_executor = security_executor or SecurityControlledExecutor(executor, security)
        self._availability_probes: dict[str, AvailabilityProbe] = {}

    def register_availability_probe(self, capability_id: str, probe: AvailabilityProbe) -> None:
        """Register an optional non-mutating readiness probe for a capability."""
        self.capability_registry.get(capability_id)
        if not callable(probe):
            raise TypeError("probe must be callable")
        if capability_id in self._availability_probes:
            raise ValueError(f"Un availability probe existe déjà pour '{capability_id}'.")
        self._availability_probes[capability_id] = probe

    def discover(
        self,
        *,
        agent_ids: Iterable[str] = (),
        subject_id: str | None = None,
        compatible_capabilities: Iterable[str] | None = None,
        subject_type: str = "principal",
        scope: str = "global",
    ) -> tuple[CapabilityCandidate, ...]:
        """Discover declared capabilities and report readiness per candidate agent.

        Without agent_ids, results are descriptive (DECLARED) and cannot be
        interpreted as authorization or assignment.
        """
        normalized_agents = tuple(dict.fromkeys(agent_ids))
        for agent_id in normalized_agents:
            self.agent_registry.get(agent_id)
        compatible = None if compatible_capabilities is None else set(compatible_capabilities)
        candidates: list[CapabilityCandidate] = []
        for capability in self.capability_registry.list_capabilities():
            targets: tuple[str | None, ...] = normalized_agents or (None,)
            for agent_id in targets:
                candidates.append(
                    self._inspect(capability.id, agent_id, subject_id, compatible, subject_type, scope)
                )
        return tuple(candidates)

    def resolve(
        self,
        *,
        agent_ids: Iterable[str],
        subject_id: str,
        required_capabilities: Iterable[str] = (),
        preferred_capabilities: Iterable[str] = (),
        subject_type: str = "principal",
        scope: str = "global",
    ) -> CapabilityResolution:
        """Resolve mission requirements against already-assigned, ready agents.

        Agent order is preserved as the deterministic team allocation priority.
        No assignment or permission is created by this method.
        """
        targets = tuple(dict.fromkeys(agent_ids))
        if not targets:
            raise ValueError("agent_ids must contain at least one agent")
        if not isinstance(subject_id, str) or not subject_id.strip():
            raise ValueError("subject_id must be a non-empty string")
        for agent_id in targets:
            self.agent_registry.get(agent_id)

        required = tuple(dict.fromkeys(required_capabilities))
        preferred = tuple(item for item in dict.fromkeys(preferred_capabilities) if item not in required)
        allocations: list[CapabilityAllocation] = []
        rejected: list[CapabilityCandidate] = []
        missing: list[str] = []

        for capability_id in required + preferred:
            chosen: str | None = None
            for agent_id in targets:
                candidate = self._inspect(capability_id, agent_id, subject_id, None, subject_type, scope)
                if candidate.available:
                    chosen = agent_id
                    break
                rejected.append(candidate)
            if chosen is not None:
                allocations.append(CapabilityAllocation(capability_id, chosen))
            elif capability_id in required:
                missing.append(capability_id)

        return CapabilityResolution(tuple(allocations), tuple(missing), tuple(rejected))

    def resolve_for_team(
        self,
        *,
        team_id: str,
        subject_id: str,
        pole_id: str | None = None,
        required_capabilities: Iterable[str] = (),
        preferred_capabilities: Iterable[str] = (),
        subject_type: str = "principal",
        scope: str = "global",
    ) -> CapabilityResolution:
        """Resolve mission needs against the registered members of an existing team."""
        team = self._get_team(team_id, pole_id)
        return self.resolve(
            agent_ids=(agent.id for agent in team.agents),
            subject_id=subject_id,
            required_capabilities=required_capabilities,
            preferred_capabilities=preferred_capabilities,
            subject_type=subject_type,
            scope=scope,
        )

    def assign_to_team(
        self,
        *,
        team_id: str,
        capability_ids: Iterable[str],
        pole_id: str | None = None,
    ) -> None:
        """Explicitly assign capabilities to each registered member of a team."""
        team = self._get_team(team_id, pole_id)
        self.assign(
            agent_ids=(agent.id for agent in team.agents),
            capability_ids=capability_ids,
        )

    def _get_team(self, team_id: str, pole_id: str | None):
        if self.organization is None:
            raise RuntimeError("L'organisation n'est pas configurée pour résoudre une équipe.")
        if pole_id is not None:
            return self.organization.get_team(pole_id, team_id)
        matches = [
            team
            for pole in self.organization.organization.poles
            for team in pole.teams
            if team.id == team_id
        ]
        if not matches:
            raise KeyError(team_id)
        if len(matches) > 1:
            raise ValueError(f"L'identifiant d'équipe '{team_id}' est ambigu sans pole_id.")
        return matches[0]

    def assign(self, *, agent_ids: Iterable[str], capability_ids: Iterable[str]) -> None:
        """Explicitly assign capabilities to agents; never modifies permissions."""
        targets = tuple(dict.fromkeys(agent_ids))
        capabilities = tuple(dict.fromkeys(capability_ids))
        if not targets or not capabilities:
            raise ValueError("agent_ids and capability_ids must both be non-empty")
        agents = [self.agent_registry.get(agent_id) for agent_id in targets]
        for capability_id in capabilities:
            self.capability_registry.get(capability_id)
        pending = [
            (agent.id, capability_id)
            for agent in agents
            for capability_id in capabilities
            if not self.assignment.has_capability(agent.id, capability_id)
        ]
        # Existing assignments are left untouched; newly added assignments are
        # rolled back if a later mutation fails.
        applied: list[tuple[str, str]] = []
        try:
            for agent_id, capability_id in pending:
                self.assignment.assign(agent_id, capability_id)
                applied.append((agent_id, capability_id))
        except Exception:
            for agent_id, capability_id in reversed(applied):
                self.assignment.unassign(agent_id, capability_id)
            raise

    def can_execute(
        self, *, subject_id: str, agent_id: str, capability_id: str,
        subject_type: str = "principal", scope: str = "global",
    ) -> bool:
        """Return true only when lifecycle, assignment, implementation and policy pass."""
        return self._inspect(
            capability_id, agent_id, subject_id, None, subject_type, scope
        ).available

    def execute(
        self,
        *,
        subject_id: str,
        agent_id: str,
        capability_id: str,
        payload: Any = None,
        subject_type: str = "principal",
        scope: str = "global",
        consume_authorization: bool = True,
    ) -> Any:
        """Execute after a fresh broker check and the authoritative security check."""
        candidate = self._inspect(capability_id, agent_id, subject_id, None, subject_type, scope)
        if candidate.status is CapabilityStatus.NOT_FOUND:
            raise KeyError(capability_id)
        capability = self.capability_registry.get(capability_id)
        resource = capability.permission_resource or f"capability:{capability_id}"
        consume_at_dispatch = consume_authorization and not resource.startswith("tool:")
        if candidate.status is CapabilityStatus.UNAUTHORIZED:
            # Let the authoritative executor create a durable pending request.
            # It still denies this attempt; approval never resumes execution.
            return self.security_executor.execute(
                subject_id, agent_id, capability_id, payload,
                subject_type=subject_type, scope=scope,
                consume_authorization=consume_at_dispatch,
            )
        if candidate.status in {
            CapabilityStatus.AUTHORIZATION_REQUIRED,
            CapabilityStatus.NOT_ASSIGNED,
            CapabilityStatus.AGENT_INACTIVE,
        }:
            raise PermissionError(candidate.reason)
        if not candidate.available:
            raise LookupError(candidate.reason)
        # SecurityControlledExecutor repeats authorization immediately before
        # dispatch, so discovery cannot be used as a stale authorization token.
        return self.security_executor.execute(
            subject_id, agent_id, capability_id, payload,
            subject_type=subject_type, scope=scope,
            consume_authorization=consume_at_dispatch,
        )

    def _inspect(
        self,
        capability_id: str,
        agent_id: str | None,
        subject_id: str | None,
        compatible: set[str] | None,
        subject_type: str,
        scope: str,
    ) -> CapabilityCandidate:
        try:
            capability = self.capability_registry.get(capability_id)
        except KeyError:
            return CapabilityCandidate(
                capability_id, agent_id, "", "", "unknown",
                CapabilityStatus.NOT_FOUND, "La capacité n'est pas enregistrée.",
            )

        def result(status: CapabilityStatus, reason: str) -> CapabilityCandidate:
            return CapabilityCandidate(
                capability.id, agent_id, capability.name, capability.description,
                capability.risk_level, status, reason,
            )

        if compatible is not None and capability_id not in compatible:
            return result(CapabilityStatus.INCOMPATIBLE, "La capacité ne correspond pas aux besoins déclarés.")
        if self.resource_catalog is not None:
            descriptor_ids = (capability_id, f"tool/{capability_id}", f"capability/{capability_id}")
            descriptors = [
                self.resource_catalog.get(item)
                for item in descriptor_ids
                if self.resource_catalog.contains(item)
            ]
            if descriptors and not any(item.enabled for item in descriptors):
                return result(CapabilityStatus.DISABLED, "La capacité ou son outil associé est désactivé.")
        if not self.executor.has_handler(capability_id):
            return result(CapabilityStatus.MISSING_HANDLER, "Aucune implémentation n'est enregistrée.")
        probe = self._availability_probes.get(capability_id)
        if probe is not None:
            try:
                if probe() is not True:
                    return result(CapabilityStatus.UNAVAILABLE, "Le contrôle de disponibilité a échoué.")
            except Exception:
                return result(CapabilityStatus.UNAVAILABLE, "Le contrôle de disponibilité a échoué.")
        if agent_id is None:
            return result(CapabilityStatus.DECLARED, "Capacité déclarée ; agent, affectation et autorisation non vérifiés.")
        self.agent_registry.get(agent_id)
        if not self.lifecycle.is_active(agent_id):
            return result(CapabilityStatus.AGENT_INACTIVE, "L'agent n'est pas actif.")
        if not self.assignment.has_capability(agent_id, capability_id):
            return result(CapabilityStatus.NOT_ASSIGNED, "La capacité n'est pas affectée à cet agent.")
        if not capability.requires_permission:
            return result(
                CapabilityStatus.AVAILABLE,
                "Capacité interne sans effet externe ; aucune permission utilisateur requise.",
            )
        if subject_id is None or not subject_id.strip():
            return result(CapabilityStatus.AUTHORIZATION_REQUIRED, "Un sujet doit être fourni pour vérifier l'autorisation.")
        resource = capability.permission_resource or f"capability:{capability_id}"
        if not self.security.is_allowed(
            subject_id, capability.permission_action, resource,
            subject_type=subject_type, scope=scope,
        ):
            return result(CapabilityStatus.UNAUTHORIZED, "L'autorisation explicite est absente.")
        return result(CapabilityStatus.AVAILABLE, "Capacité affectée, implémentée, disponible et autorisée.")


__all__ = [
    "CapabilityAllocation",
    "CapabilityBroker",
    "CapabilityCandidate",
    "CapabilityResolution",
    "CapabilityStatus",
]
