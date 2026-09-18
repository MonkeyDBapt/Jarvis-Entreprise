"""Transport-neutral input/output contracts for JARVIS interfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping
from uuid import uuid4


def _validate_id(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty identifier")
    return value


@dataclass(frozen=True, slots=True)
class InterfaceInput:
    """Normalized input entering JARVIS through an interface boundary."""

    interface_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: str(uuid4()))
    correlation_id: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    project_id: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_id(self.interface_id, "interface_id")
        _validate_id(self.request_id, "request_id")
        if not isinstance(self.payload, Mapping):
            raise TypeError("payload must be a mapping")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping")
        if self.correlation_id is not None:
            _validate_id(self.correlation_id, "correlation_id")
        if self.session_id is not None:
            _validate_id(self.session_id, "session_id")
        if self.user_id is not None:
            _validate_id(self.user_id, "user_id")
        if self.project_id is not None:
            _validate_id(self.project_id, "project_id")


@dataclass(frozen=True, slots=True)
class InterfaceOutput:
    """Normalized output leaving JARVIS through an interface boundary."""

    interface_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    success: bool = True
    error: str | None = None
    request_id: str | None = None
    correlation_id: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    project_id: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _validate_id(self.interface_id, "interface_id")
        if not isinstance(self.payload, Mapping):
            raise TypeError("payload must be a mapping")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping")
        if self.request_id is not None:
            _validate_id(self.request_id, "request_id")
        if self.correlation_id is not None:
            _validate_id(self.correlation_id, "correlation_id")
        if self.session_id is not None:
            _validate_id(self.session_id, "session_id")
        if self.user_id is not None:
            _validate_id(self.user_id, "user_id")
        if self.project_id is not None:
            _validate_id(self.project_id, "project_id")
        if self.error is not None and not isinstance(self.error, str):
            raise TypeError("error must be a string or None")
        if self.success and self.error is not None:
            raise ValueError("a successful output must not contain an error")
        if not self.success and self.error is None:
            raise ValueError("a failed output must contain an error")


__all__ = ["InterfaceInput", "InterfaceOutput"]
