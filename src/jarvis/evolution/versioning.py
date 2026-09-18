"""Versioning and rollback contracts for controlled JARVIS evolution.

This module records immutable evolution versions and exposes an explicit,
governed rollback operation. It does not mutate the system implicitly: the
caller supplies the restoration callback and the existing governance and
validation gates remain mandatory.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable


class VersionStatus(str, Enum):
    """Lifecycle state of a recorded system version."""

    ACTIVE = "active"
    SUPERSEDED = "superseded"
    INVALIDATED = "invalidated"


class RollbackStatus(str, Enum):
    """Outcome of an explicit rollback attempt."""

    ROLLED_BACK = "rolled_back"
    BLOCKED = "blocked"
    FAILED_VALIDATION = "failed_validation"
    UNKNOWN_VERSION = "unknown_version"
    ALREADY_CURRENT = "already_current"


@dataclass(frozen=True)
class EvolutionVersion:
    """Immutable record identifying a restorable system state."""

    id: str
    parent_id: str | None = None
    revision: str = ""
    state_fingerprint: str = ""
    status: VersionStatus = VersionStatus.ACTIVE
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("L'identifiant de version ne peut pas être vide.")
        if self.parent_id is not None and not self.parent_id.strip():
            raise ValueError("L'identifiant de version parente ne peut pas être vide.")


@dataclass(frozen=True)
class RollbackResult:
    """Immutable result of a rollback attempt."""

    rollback_id: str
    from_version: str
    target_version: str
    status: RollbackStatus
    applied: bool
    reason: str

    def __post_init__(self) -> None:
        for value, label in (
            (self.rollback_id, "rollback"),
            (self.from_version, "version courante"),
            (self.target_version, "version cible"),
            (self.reason, "justification"),
        ):
            if not value.strip():
                raise ValueError(f"L'identifiant/la {label} ne peut pas être vide.")
        if self.status is RollbackStatus.ROLLED_BACK and not self.applied:
            raise ValueError("Un rollback réussi doit être marqué comme appliqué.")
        if self.status is not RollbackStatus.ROLLED_BACK and self.applied:
            raise ValueError("Un rollback non réussi ne peut pas être marqué comme appliqué.")


class VersionRegistry:
    """In-memory registry for immutable versions and explicit rollback."""

    def __init__(self) -> None:
        self._versions: dict[str, EvolutionVersion] = {}
        self._current_id: str | None = None

    def register(self, version: EvolutionVersion) -> None:
        """Register a version once and make the first version current."""
        if version.id in self._versions:
            raise ValueError(f"La version {version.id!r} existe déjà.")
        if version.parent_id is not None and version.parent_id not in self._versions:
            raise ValueError("La version parente doit être enregistrée avant la nouvelle version.")
        self._versions[version.id] = version
        if self._current_id is None:
            self._current_id = version.id

    @property
    def current(self) -> EvolutionVersion:
        if self._current_id is None:
            raise LookupError("Aucune version courante n'est enregistrée.")
        return self._versions[self._current_id]

    def get(self, version_id: str) -> EvolutionVersion:
        try:
            return self._versions[version_id]
        except KeyError as exc:
            raise LookupError(f"Version inconnue : {version_id!r}.") from exc

    def promote(
        self,
        version_id: str,
        *,
        control_check: Callable[[], bool],
        validation_check: Callable[[EvolutionVersion], bool],
    ) -> bool:
        """Explicitly activate a known version after governance and validation."""
        target = self.get(version_id)
        if target.id == self._current_id:
            return True
        if not control_check() or not validation_check(target):
            return False
        current = self.current
        self._versions[current.id] = EvolutionVersion(
            id=current.id,
            parent_id=current.parent_id,
            revision=current.revision,
            state_fingerprint=current.state_fingerprint,
            status=VersionStatus.SUPERSEDED,
            reason=current.reason,
        )
        self._versions[target.id] = EvolutionVersion(
            id=target.id,
            parent_id=target.parent_id,
            revision=target.revision,
            state_fingerprint=target.state_fingerprint,
            status=VersionStatus.ACTIVE,
            reason=target.reason,
        )
        self._current_id = target.id
        return True

    def rollback(
        self,
        target_version: str,
        *,
        rollback_id: str,
        control_check: Callable[[], bool],
        validation_check: Callable[[EvolutionVersion], bool],
        restore: Callable[[EvolutionVersion], None],
    ) -> RollbackResult:
        """Restore a known version only after explicit control and validation."""
        current = self.current
        if target_version not in self._versions:
            return RollbackResult(
                rollback_id=rollback_id,
                from_version=current.id,
                target_version=target_version,
                status=RollbackStatus.UNKNOWN_VERSION,
                applied=False,
                reason="La version cible n'est pas enregistrée.",
            )

        target = self._versions[target_version]
        if target.id == current.id:
            return RollbackResult(
                rollback_id=rollback_id,
                from_version=current.id,
                target_version=target.id,
                status=RollbackStatus.ALREADY_CURRENT,
                applied=False,
                reason="La version cible est déjà la version courante.",
            )

        if not control_check():
            return RollbackResult(
                rollback_id=rollback_id,
                from_version=current.id,
                target_version=target.id,
                status=RollbackStatus.BLOCKED,
                applied=False,
                reason="Le contrôle de gouvernance/autorisation a refusé le rollback.",
            )

        if not validation_check(target):
            return RollbackResult(
                rollback_id=rollback_id,
                from_version=current.id,
                target_version=target.id,
                status=RollbackStatus.FAILED_VALIDATION,
                applied=False,
                reason="La validation de la version cible a échoué.",
            )

        restore(target)
        self._current_id = target.id
        self._versions[current.id] = EvolutionVersion(
            id=current.id,
            parent_id=current.parent_id,
            revision=current.revision,
            state_fingerprint=current.state_fingerprint,
            status=VersionStatus.SUPERSEDED,
            reason=current.reason,
        )
        return RollbackResult(
            rollback_id=rollback_id,
            from_version=current.id,
            target_version=target.id,
            status=RollbackStatus.ROLLED_BACK,
            applied=True,
            reason="Contrôle et validation réussis ; restauration exécutée explicitement.",
        )
