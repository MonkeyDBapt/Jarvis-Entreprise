"""Domain models for controlled JARVIS evolution.

The model is declarative only: it describes a proposed change and its target.
It does not apply mutations, execute code, or bypass existing governance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EvolutionStatus(str, Enum):
    """Lifecycle state of an evolution proposal."""

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    APPLIED = "applied"
    ROLLED_BACK = "rolled_back"


class EvolutionTarget(str, Enum):
    """Supported logical targets for an evolution change."""

    ORGANIZATION = "organization"
    AGENT = "agent"
    CAPABILITY = "capability"
    MEMORY = "memory"
    INTELLIGENCE = "intelligence"
    COMMUNICATION = "communication"
    PERMISSIONS = "permissions"
    VERIFICATION = "verification"
    RESILIENCE = "resilience"
    ORCHESTRATION = "orchestration"
    INFRASTRUCTURE = "infrastructure"


@dataclass(frozen=True)
class EvolutionChange:
    """A single declarative change within an evolution proposal."""

    target: EvolutionTarget
    operation: str
    identifier: str
    reason: str = ""
    before: object | None = None
    after: object | None = None

    def __post_init__(self) -> None:
        if not self.operation.strip():
            raise ValueError("L'opération d'évolution ne peut pas être vide.")
        if not self.identifier.strip():
            raise ValueError("L'identifiant de la cible ne peut pas être vide.")


@dataclass(frozen=True)
class EvolutionProposal:
    """A validated description of a possible system evolution.

    Proposals remain inert until a later phase explicitly evaluates and applies
    them through the existing permission, verification and resilience layers.
    """

    id: str
    title: str
    changes: tuple[EvolutionChange, ...] = field(default_factory=tuple)
    status: EvolutionStatus = EvolutionStatus.PROPOSED
    rationale: str = ""

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant de la proposition ne peut pas être vide.")
        if not self.title.strip():
            raise ValueError("Le titre de la proposition ne peut pas être vide.")
        if not self.changes:
            raise ValueError("Une proposition doit contenir au moins une évolution.")

    @property
    def targets(self) -> frozenset[EvolutionTarget]:
        """Return the distinct logical targets affected by the proposal."""
        return frozenset(change.target for change in self.changes)
