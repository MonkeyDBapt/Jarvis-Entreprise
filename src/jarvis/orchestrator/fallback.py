"""Provider-neutral resource fallback for orchestration execution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ResourceFailureKind(str, Enum):
    """Failure categories relevant to resource fallback."""

    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    EXECUTION = "execution"


@dataclass(frozen=True)
class ResourceFallbackAttempt:
    """Minimal trace of one failed resource execution."""

    resource_id: str
    kind: ResourceFailureKind
    error_type: str
    reason: str


class ResourceFallback:
    """Bounded controller for re-selection after a resource execution failure."""

    def __init__(self, max_attempts: int = 2) -> None:
        if max_attempts < 1:
            raise ValueError("Le nombre maximal de tentatives doit être supérieur à zéro.")
        self.max_attempts = max_attempts
        self.attempts: list[ResourceFallbackAttempt] = []
        self.excluded_resources: set[str] = set()

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)

    def classify(self, exc: Exception) -> ResourceFailureKind:
        if isinstance(exc, TimeoutError):
            return ResourceFailureKind.TIMEOUT
        if isinstance(exc, (ConnectionError, OSError)):
            return ResourceFailureKind.UNAVAILABLE
        return ResourceFailureKind.EXECUTION

    def can_fallback(self, *, resource_id: str, exc: Exception) -> bool:
        if resource_id in self.excluded_resources:
            return False
        if self.attempt_count >= self.max_attempts:
            return False
        return True

    def record_failure(self, resource_id: str, exc: Exception) -> ResourceFallbackAttempt:
        kind = self.classify(exc)
        attempt = ResourceFallbackAttempt(
            resource_id=resource_id,
            kind=kind,
            error_type=type(exc).__name__,
            reason=str(exc),
        )
        self.attempts.append(attempt)
        self.excluded_resources.add(resource_id)
        return attempt


__all__ = [
    "ResourceFallback",
    "ResourceFallbackAttempt",
    "ResourceFailureKind",
]
