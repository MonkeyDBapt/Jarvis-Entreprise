"""Human-governed approval contracts for controlled JARVIS evolution.

Approvals are an explicit governance signal. They never grant permissions by
themselves; the existing control_check remains authoritative.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EvolutionApprovalStatus(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True)
class EvolutionApproval:
    """Immutable human/governance approval bound to one evolution plan."""

    approval_id: str
    plan_id: str
    approver_id: str
    status: EvolutionApprovalStatus
    rationale: str

    def __post_init__(self) -> None:
        for value, label in (
            (self.approval_id, "approval_id"),
            (self.plan_id, "plan_id"),
            (self.approver_id, "approver_id"),
            (self.rationale, "rationale"),
        ):
            if not value.strip():
                raise ValueError(f"{label} must not be empty")

    @property
    def approved(self) -> bool:
        return self.status is EvolutionApprovalStatus.APPROVED


def is_valid_for_plan(approval: EvolutionApproval | None, plan_id: str) -> bool:
    """Return whether an explicit approval authorizes the supplied plan."""
    return (
        approval is not None
        and approval.approved
        and approval.plan_id == plan_id
    )


__all__ = [
    "EvolutionApproval",
    "EvolutionApprovalStatus",
    "is_valid_for_plan",
]
