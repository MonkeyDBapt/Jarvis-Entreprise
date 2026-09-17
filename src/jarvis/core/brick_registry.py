"""Registry for declarative JARVIS specialized bricks."""

from __future__ import annotations

from .brick import SpecializedBrick


class SpecializedBrickRegistry:
    """Central index of specialized brick definitions, independent from execution."""

    def __init__(self) -> None:
        self._bricks: dict[str, SpecializedBrick] = {}

    def register(self, brick: SpecializedBrick) -> None:
        """Register a brick under its stable identifier."""
        if brick.id in self._bricks:
            raise ValueError(f"La brique '{brick.id}' est déjà enregistrée.")
        self._bricks[brick.id] = brick

    def get(self, brick_id: str) -> SpecializedBrick:
        """Return a registered brick or raise KeyError when unknown."""
        return self._bricks[brick_id]

    def unregister(self, brick_id: str) -> SpecializedBrick:
        """Remove and return a registered brick."""
        return self._bricks.pop(brick_id)

    def contains(self, brick_id: str) -> bool:
        """Return whether a brick is registered."""
        return brick_id in self._bricks

    def list_bricks(self) -> list[SpecializedBrick]:
        """Return registered bricks in registration order."""
        return list(self._bricks.values())

    def __len__(self) -> int:
        return len(self._bricks)
