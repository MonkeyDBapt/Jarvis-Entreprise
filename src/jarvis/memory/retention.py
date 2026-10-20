"""Configurable, opt-in retention periods for explicit user-context memories."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from types import MappingProxyType
from typing import Mapping

from jarvis.memory.lifecycle import expiration_metadata

_RETENTION_CATEGORIES = frozenset({"profile", "preference", "project", "conversation"})
_ENV_PREFIX = "JARVIS_MEMORY_RETENTION_DAYS_"
_MAX_RETENTION_DAYS = 36500


@dataclass(frozen=True, slots=True)
class MemoryRetentionPolicy:
    """Opt-in per-category retention policy; an omitted category never expires automatically."""

    days_by_category: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        normalized: dict[str, int] = {}
        for category, days in self.days_by_category.items():
            if category not in _RETENTION_CATEGORIES:
                raise ValueError(f"Catégorie de rétention inconnue : {category!r}.")
            if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= _MAX_RETENTION_DAYS:
                raise ValueError(
                    f"La durée de rétention pour {category!r} doit être comprise entre 1 et "
                    f"{_MAX_RETENTION_DAYS} jours."
                )
            normalized[category] = days
        object.__setattr__(self, "days_by_category", MappingProxyType(normalized))

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "MemoryRetentionPolicy":
        """Read optional category-specific day limits without changing defaults."""
        values = os.environ if environ is None else environ
        configured: dict[str, int] = {}
        for category in sorted(_RETENTION_CATEGORIES):
            variable = _ENV_PREFIX + category.upper()
            raw = values.get(variable)
            if raw is None or not raw.strip():
                continue
            try:
                days = int(raw.strip())
            except ValueError as exc:
                raise ValueError(f"{variable} doit être un nombre entier de jours.") from exc
            if not 1 <= days <= _MAX_RETENTION_DAYS:
                raise ValueError(
                    f"{variable} doit être compris entre 1 et {_MAX_RETENTION_DAYS} jours."
                )
            configured[category] = days
        return cls(configured)

    def days_for(self, category: str) -> int | None:
        """Return the configured retention period, or None when retention is disabled."""
        return self.days_by_category.get(category)

    def expiration_for(
        self,
        category: str,
        *,
        now: datetime | None = None,
    ) -> dict[str, str]:
        """Return expiry metadata for a configured category, or an empty mapping otherwise."""
        days = self.days_for(category)
        if days is None:
            return {}
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("La date de référence de rétention doit être timezone-aware.")
        expires_at = current.astimezone(timezone.utc) + timedelta(days=days)
        return expiration_metadata(expires_at)


__all__ = ["MemoryRetentionPolicy"]
