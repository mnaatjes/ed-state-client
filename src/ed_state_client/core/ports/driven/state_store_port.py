"""Driven (outbound / secondary) port contract for GameState storage."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ...domain.game_state import GameState
from ..base import DrivenPort


@runtime_checkable
class StateStorePort(DrivenPort, Protocol):
    """Secondary port implemented by in-memory or persistent state store adapters."""

    def load_state(self) -> GameState:
        """Returns the current persisted immutable GameState snapshot."""
        ...

    def save_state(self, state: GameState) -> None:
        """Persists a new immutable GameState snapshot."""
        ...
