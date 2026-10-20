"""Runtime interfaces used by JARVIS Enterprise adapters."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class AgentRuntime(Protocol):
    """Stable JARVIS-facing contract for an executable agent runtime."""

    def chat(
        self,
        message: str,
        *,
        model: str = "",
        session_id: str | None = None,
        task_id: str | None = None,
        max_iterations: int = 20,
        timeout: float | None = None,
        provider: str | None = None,
        base_url: str | None = None,
        api_mode: str | None = None,
    ) -> str:
        """Execute one agent request and return its final textual response."""
        ...
