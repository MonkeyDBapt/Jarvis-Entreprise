"""Normalized execution result contract for JARVIS Enterprise."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class ExecutionStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    DENIED = "denied"
    UNAVAILABLE = "unavailable"


class ExecutionErrorKind(str, Enum):
    NONE = "none"
    PERMISSION = "permission"
    NOT_FOUND = "not_found"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    EXECUTION = "execution"
    INVALID_RESULT = "invalid_result"


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    """Provider-neutral outcome returned by executable resources."""

    resource_id: str
    status: ExecutionStatus
    value: Any = None
    error_kind: ExecutionErrorKind = ExecutionErrorKind.NONE
    message: str = ""
    attempts: int = 1
    metadata: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.resource_id.strip():
            raise ValueError("resource_id must not be empty")
        if self.attempts < 1:
            raise ValueError("attempts must be at least 1")
        if self.status is ExecutionStatus.SUCCESS and self.error_kind is not ExecutionErrorKind.NONE:
            raise ValueError("successful execution cannot carry an error kind")
        if self.status is not ExecutionStatus.SUCCESS and self.error_kind is ExecutionErrorKind.NONE:
            raise ValueError("failed execution must carry an error kind")

    @property
    def ok(self) -> bool:
        return self.status is ExecutionStatus.SUCCESS

    @classmethod
    def success(cls, resource_id: str, value: Any = None, *, attempts: int = 1, metadata: Mapping[str, object] | None = None) -> "ExecutionResult":
        return cls(resource_id, ExecutionStatus.SUCCESS, value, metadata=metadata or {}, attempts=attempts)

    @classmethod
    def failure(
        cls,
        resource_id: str,
        error_kind: ExecutionErrorKind,
        message: str,
        *,
        status: ExecutionStatus = ExecutionStatus.FAILED,
        attempts: int = 1,
        metadata: Mapping[str, object] | None = None,
    ) -> "ExecutionResult":
        return cls(resource_id, status, error_kind=error_kind, message=message, attempts=attempts, metadata=metadata or {})
