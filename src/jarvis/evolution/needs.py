"""Detection contracts for controlled JARVIS evolution.

This module turns explicit signals from already-existing JARVIS domains into
inert evolution needs. Detection never creates, accepts, applies or executes
an evolution proposal.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .models import EvolutionTarget


class EvolutionNeedSource(str, Enum):
    """Domain that reported a reason to consider an evolution."""

    OBSERVABILITY = "observability"
    ANOMALY = "anomaly"
    PERFORMANCE = "performance"
    CAPABILITY = "capability"
    AGENT = "agent"
    USER = "user"
    INFRASTRUCTURE = "infrastructure"


@dataclass(frozen=True)
class EvolutionSignal:
    """Explicit evidence that may justify considering an evolution."""

    source: EvolutionNeedSource
    description: str
    target: EvolutionTarget
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.description.strip():
            raise ValueError("La description du signal ne peut pas être vide.")
        if not self.evidence:
            raise ValueError("Un signal d'évolution doit contenir au moins une preuve.")
        if any(not item.strip() for item in self.evidence):
            raise ValueError("Les preuves d'un signal ne peuvent pas être vides.")


@dataclass(frozen=True)
class EvolutionNeed:
    """An identified need for possible future evolution.

    A need is deliberately not an evolution proposal: it contains no mutation
    operation and cannot be applied by itself.
    """

    id: str
    title: str
    source: EvolutionNeedSource
    target: EvolutionTarget
    rationale: str
    evidence: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant du besoin ne peut pas être vide.")
        if not self.title.strip():
            raise ValueError("Le titre du besoin ne peut pas être vide.")
        if not self.rationale.strip():
            raise ValueError("La justification du besoin ne peut pas être vide.")
        if not self.evidence:
            raise ValueError("Un besoin d'évolution doit contenir au moins une preuve.")


class EvolutionNeedDetector:
    """Convert explicit signals into inert evolution needs."""

    def detect(self, signal: EvolutionSignal, *, need_id: str, title: str) -> EvolutionNeed:
        """Create a need from a signal without deciding or applying an evolution."""
        return EvolutionNeed(
            id=need_id,
            title=title,
            source=signal.source,
            target=signal.target,
            rationale=signal.description,
            evidence=signal.evidence,
        )
