"""In-memory test double for StateStorePort satisfying HEXA-TRUTH-27."""

from __future__ import annotations

from ed_state_client.core.domain.game_state import GameState
from ed_state_client.core.ports.driven.state_store_port import StateStorePort


class FakeStateStoreAdapter(StateStorePort):
    """Lightweight test double recording saved GameState snapshots."""

    def __init__(self, initial_state: GameState | None = None) -> None:
        self._state: GameState = initial_state if initial_state is not None else GameState()
        self.save_count: int = 0

    def load_state(self) -> GameState:
        return self._state

    def save_state(self, state: GameState) -> None:
        self._state = state
        self.save_count += 1
