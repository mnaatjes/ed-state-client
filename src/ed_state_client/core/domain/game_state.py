"""Immutable GameState aggregate and pure top-level state reducer."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..._generated.reducers.exploration import SystemExplorationState, reduce_exploration
from ..._generated.reducers.location import LocationState, reduce_location
from ..._generated.reducers.ship import ShipState, reduce_ship
from .exceptions import DomainValidationError


@dataclass(frozen=True)
class GameProcessSlice:
    """Immutable host OS game-client process lifecycle slice (ADR 0010)."""

    state: str = "STOPPED"
    is_running: bool = False
    pid: int | None = None
    process_name: str | None = None
    exit_reason: str | None = None

    def __post_init__(self) -> None:
        """Enforces process slice invariants."""
        if not self.state.strip():
            raise DomainValidationError("process state must be non-empty")
        if self.pid is not None and self.pid <= 0:
            raise DomainValidationError("process pid must be positive when set")


@dataclass(frozen=True)
class GameState:
    """Immutable aggregate of all compiled runtime state slices and process lifecycle state."""

    location: LocationState = field(default_factory=LocationState)
    ship: ShipState = field(default_factory=ShipState)
    exploration: SystemExplorationState = field(default_factory=SystemExplorationState)
    process: GameProcessSlice = field(default_factory=GameProcessSlice)
    sequence: int = 0

    def __post_init__(self) -> None:
        """Enforces domain aggregate invariants."""
        if self.sequence < 0:
            raise DomainValidationError("sequence cannot be negative")


def _reduce_game_process(current: GameProcessSlice, event: object) -> GameProcessSlice:
    """Purely reduce a GameProcessEvent control-plane frame into GameProcessSlice."""
    if type(event).__name__ != "GameProcessEvent":
        return current

    state_val = getattr(event, "state", None)
    is_running_val = getattr(event, "is_running", None)
    if not isinstance(state_val, str) or not isinstance(is_running_val, bool):
        return current

    raw_pid = getattr(event, "pid", None)
    pid_val = (
        raw_pid
        if isinstance(raw_pid, int) and not isinstance(raw_pid, bool) and raw_pid > 0
        else None
    )
    raw_name = getattr(event, "process_name", None)
    name_val = raw_name if isinstance(raw_name, str) else None
    raw_exit = getattr(event, "exit_reason", None)
    exit_val = raw_exit if isinstance(raw_exit, str) else None

    updated = GameProcessSlice(
        state=state_val,
        is_running=is_running_val,
        pid=pid_val,
        process_name=name_val,
        exit_reason=exit_val,
    )
    if updated == current:
        return current
    return updated


def reduce_game_state(state: GameState, event: object) -> GameState:
    """Purely reduces one hydrated event across all registered slice reducers."""
    new_location = reduce_location(state.location, event)
    new_exploration = reduce_exploration(state.exploration, event)
    new_ship = reduce_ship(state.ship, event)
    new_process = _reduce_game_process(state.process, event)
    candidate = GameState(
        location=new_location,
        ship=new_ship,
        exploration=new_exploration,
        process=new_process,
        sequence=state.sequence,
    )
    if candidate == state:
        return state
    return GameState(
        location=new_location,
        ship=new_ship,
        exploration=new_exploration,
        process=new_process,
        sequence=state.sequence + 1,
    )
