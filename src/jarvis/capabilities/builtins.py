"""Built-in low-risk capabilities and their concrete handlers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jarvis.core import Capability

from .calculator import execute_calculator
from .response import execute_response
from .time_now import execute_time_now
from .unit_convert import execute_unit_convert


BUILTIN_CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        id="response",
        name="Response",
        description="Return an already-produced JARVIS response.",
        risk_level="low",
        permission_resource="capability:response",
        requires_permission=False,
    ),
    Capability(
        id="calculator",
        name="Calculator",
        description="Evaluate a bounded arithmetic expression without code execution.",
        risk_level="low",
        permission_resource="capability:calculator",
    ),
    Capability(
        id="unit_convert",
        name="Unit conversion",
        description="Convert bounded numeric values between supported length, mass and temperature units.",
        risk_level="low",
        permission_resource="capability:unit_convert",
    ),
    Capability(
        id="time_now",
        name="Current time",
        description="Return the current UTC time.",
        risk_level="low",
        permission_resource="capability:time_now",
    ),
)

BUILTIN_HANDLERS: dict[str, Callable[[Any], Any]] = {
    "response": execute_response,
    "calculator": execute_calculator,
    "time_now": execute_time_now,
    "unit_convert": execute_unit_convert,
}


def builtin_capability(capability_id: str) -> Capability:
    """Return a fresh built-in capability definition by id."""
    for capability in BUILTIN_CAPABILITIES:
        if capability.id == capability_id:
            return Capability(
                id=capability.id,
                name=capability.name,
                description=capability.description,
                configuration=dict(capability.configuration),
                risk_level=capability.risk_level,
                permission_action=capability.permission_action,
                permission_resource=capability.permission_resource,
                requires_permission=capability.requires_permission,
            )
    raise KeyError(capability_id)
