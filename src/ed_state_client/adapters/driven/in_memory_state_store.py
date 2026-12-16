"""In-memory driven adapter implementing StateStorePort."""

from __future__ import annotations

from ...core.domain.game_state import GameState
from ...core.ports.driven.state_store_port import StateStorePort


class InMemoryStateStoreAdapter(StateStorePort):
    """Holds the current immutable GameState snapshot in process memory."""

    def __init__(self, initial_state: GameState | None = None) -> None:
        self._state: GameState = initial_state if initial_state is not None else GameState()

    def load_state(self) -> GameState:
        """Returns the current immutable GameState snapshot."""
        return self._state

    def save_state(self, state: GameState) -> None:
        """Replaces the stored GameState reference with a new immutable snapshot."""
        self._state = state
