"""Interfaces used to integrate specialized JARVIS bricks."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class SpecializedBrickAdapter(Protocol):
    """Stable JARVIS-facing contract for one executable specialized brick."""

    @property
    def brick_id(self) -> str:
        """Return the stable identifier of the adapted brick."""
        ...

    def supports(self, capability_id: str) -> bool:
        """Return whether this adapter can execute the requested capability."""
        ...

    def execute(self, capability_id: str, payload: Any = None) -> Any:
        """Execute a supported capability and return its result."""
        ...
