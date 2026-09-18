"""Safe unit-conversion capability for JARVIS Enterprise."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

_LENGTH: Final = {
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
    "km": 1000.0,
    "in": 0.0254,
    "ft": 0.3048,
    "yd": 0.9144,
    "mi": 1609.344,
}
_MASS: Final = {
    "mg": 0.001,
    "g": 1.0,
    "kg": 1000.0,
    "oz": 28.349523125,
    "lb": 453.59237,
}
_TEMPERATURES: Final = {"c", "f", "k"}


def execute_unit_convert(payload: object) -> float:
    """Convert one bounded numeric value between supported units."""
    if not isinstance(payload, Mapping):
        raise TypeError("unit_convert payload must be a mapping")
    value = payload.get("value")
    source = payload.get("from")
    target = payload.get("to")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("unit_convert value must be numeric")
    if not isinstance(source, str) or not isinstance(target, str):
        raise TypeError("unit_convert from/to must be strings")

    source = source.strip().lower()
    target = target.strip().lower()
    if source in _LENGTH and target in _LENGTH:
        result = float(value) * _LENGTH[source] / _LENGTH[target]
    elif source in _MASS and target in _MASS:
        result = float(value) * _MASS[source] / _MASS[target]
    elif source in _TEMPERATURES and target in _TEMPERATURES:
        result = _convert_temperature(float(value), source, target)
    else:
        raise ValueError("unsupported or incompatible unit conversion")

    if abs(result) > 1_000_000_000_000:
        raise ValueError("conversion result is outside the safe range")
    return result


def _convert_temperature(value: float, source: str, target: str) -> float:
    if source == target:
        return value
    if source == "c":
        kelvin = value + 273.15
    elif source == "f":
        kelvin = (value - 32.0) * 5.0 / 9.0 + 273.15
    else:
        kelvin = value

    if target == "k":
        return kelvin
    if target == "c":
        return kelvin - 273.15
    return (kelvin - 273.15) * 9.0 / 5.0 + 32.0
