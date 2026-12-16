"""Immutable GameState aggregate and pure top-level state reducer."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..._generated.reducers.location import LocationState, reduce_location
from ..._generated.reducers.ship import ShipState, reduce_ship
from .exceptions import DomainValidationError


@dataclass(frozen=True)
class GameState:
    """Immutable aggregate of all compiled runtime state slices."""

    location: LocationState = field(default_factory=LocationState)
    ship: ShipState = field(default_factory=ShipState)
    sequence: int = 0

    def __post_init__(self) -> None:
        """Enforces domain aggregate invariants."""
        if self.sequence < 0:
            raise DomainValidationError("sequence cannot be negative")


def reduce_game_state(state: GameState, event: object) -> GameState:
    """Purely reduces one hydrated event across all registered slice reducers."""
    new_location = reduce_location(state.location, event)
    new_ship = reduce_ship(state.ship, event)
    if new_location is state.location and new_ship is state.ship:
        return state
    return GameState(
        location=new_location,
        ship=new_ship,
        sequence=state.sequence + 1,
    )
