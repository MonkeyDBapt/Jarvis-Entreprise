"""Integration boundary between specialized brick definitions and adapters."""

from __future__ import annotations

from typing import Any

from ..interfaces.brick import SpecializedBrickAdapter
from .brick_registry import SpecializedBrickRegistry


class SpecializedBrickIntegration:
    """Bind registered specialized bricks to executable adapters.

    The registry remains declarative: adapters provide the execution boundary,
    while this component validates that an adapter targets a known brick and
    that requested capabilities are declared by that brick.
    """

    def __init__(self, brick_registry: SpecializedBrickRegistry) -> None:
        self.brick_registry = brick_registry
        self._adapters: dict[str, SpecializedBrickAdapter] = {}

    def register_adapter(self, adapter: SpecializedBrickAdapter) -> None:
        """Register an adapter for an existing specialized brick."""
        brick = self.brick_registry.get(adapter.brick_id)
        if adapter.brick_id in self._adapters:
            raise ValueError(
                f"Un adaptateur existe déjà pour la brique '{adapter.brick_id}'."
            )
        for capability_id in brick.capabilities:
            if not adapter.supports(capability_id):
                raise ValueError(
                    f"L'adaptateur '{adapter.brick_id}' ne supporte pas "
                    f"la capacité déclarée '{capability_id}'."
                )
        self._adapters[adapter.brick_id] = adapter

    def unregister_adapter(self, brick_id: str) -> SpecializedBrickAdapter:
        """Remove and return a brick adapter."""
        return self._adapters.pop(brick_id)

    def get_adapter(self, brick_id: str) -> SpecializedBrickAdapter:
        """Return the adapter bound to a registered brick."""
        self.brick_registry.get(brick_id)
        return self._adapters[brick_id]

    def execute(self, brick_id: str, capability_id: str, payload: Any = None) -> Any:
        """Execute a capability through the brick's adapter."""
        brick = self.brick_registry.get(brick_id)
        if capability_id not in brick.capabilities:
            raise ValueError(
                f"La capacité '{capability_id}' n'est pas déclarée par la brique '{brick_id}'."
            )
        adapter = self.get_adapter(brick_id)
        if not adapter.supports(capability_id):
            raise LookupError(
                f"L'adaptateur de la brique '{brick_id}' ne supporte pas '{capability_id}'."
            )
        return adapter.execute(capability_id, payload)

    def has_adapter(self, brick_id: str) -> bool:
        """Return whether a registered brick has an adapter."""
        self.brick_registry.get(brick_id)
        return brick_id in self._adapters
