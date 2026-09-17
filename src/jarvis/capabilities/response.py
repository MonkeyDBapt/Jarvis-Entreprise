"""First concrete capability executed by JARVIS Enterprise."""

from __future__ import annotations


def execute_response(payload: object) -> str:
    """Return the already-produced response as the concrete response capability."""
    if not isinstance(payload, str):
        raise TypeError("response capability payload must be a string")
    return payload
