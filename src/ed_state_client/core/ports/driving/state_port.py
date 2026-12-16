"""Driving (inbound / primary) CQRS port contracts for state projection."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ...domain.game_state import GameState
from ..base import DrivingPort


@runtime_checkable
class ApplyEventPort(DrivingPort, Protocol):
    """Primary command port for ingesting a single hydrated telemetry event."""

    def apply_event(self, event: object) -> GameState:
        """Reduces one telemetry event against current state and returns the resulting snapshot."""
        ...


@runtime_checkable
class GetGameStatePort(DrivingPort, Protocol):
    """Primary query port for reading the current immutable GameState snapshot."""

    def get_game_state(self) -> GameState:
        """Returns the current GameState snapshot without mutating state."""
        ...
