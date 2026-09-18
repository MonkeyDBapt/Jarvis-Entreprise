"""Current UTC time capability for JARVIS Enterprise."""

from __future__ import annotations

from datetime import datetime, timezone


def execute_time_now(payload: object = None) -> str:
    """Return the current UTC time as an ISO-8601 string."""
    if payload not in (None, ""):
        raise ValueError("time_now does not accept a payload")
    return datetime.now(timezone.utc).isoformat()
