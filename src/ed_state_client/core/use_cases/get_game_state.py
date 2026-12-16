"""Stateless query use case for retrieving the current GameState snapshot."""

from __future__ import annotations

from ..domain.game_state import GameState
from ..ports.driven.state_store_port import StateStorePort
from ..ports.driving.state_port import GetGameStatePort


class GetGameStateUseCase(GetGameStatePort):
    """Stateless query interactor returning the current immutable GameState snapshot."""

    def __init__(self, state_store: StateStorePort) -> None:
        self._state_store = state_store

    def get_game_state(self) -> GameState:
        """Returns the current GameState from the driven state store."""
        return self._state_store.load_state()
