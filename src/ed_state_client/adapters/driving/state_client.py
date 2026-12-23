"""Public driving facade adapter for querying and updating Elite Dangerous game state."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from ..._generated.reducers.exploration import SystemExplorationState
from ..._generated.reducers.location import LocationState
from ..._generated.reducers.ship import ShipState
from ...core.domain.game_state import GameState
from ...core.ports.driving.state_port import ApplyEventPort, GetGameStatePort

StateCallback = Callable[[GameState], None]


class EdStateClient:
    """Ergonomic, transport-agnostic driving facade for reactive game state projection."""

    def __init__(
        self,
        *,
        apply_event: ApplyEventPort,
        get_game_state: GetGameStatePort,
        observer: object | None = None,
    ) -> None:
        self._apply_event = apply_event
        self._get_game_state = get_game_state
        self._observer = observer
        self._subscribers: list[StateCallback] = []

    @property
    def state(self) -> GameState:
        """Returns the current immutable GameState snapshot."""
        return self._get_game_state.get_game_state()

    @property
    def location(self) -> LocationState:
        """Returns the current LocationState slice."""
        return self.state.location

    @property
    def ship(self) -> ShipState:
        """Returns the current ShipState slice."""
        return self.state.ship

    @property
    def exploration(self) -> SystemExplorationState:
        """Returns the current SystemExplorationState slice."""
        return self.state.exploration

    @property
    def slices(self) -> dict[str, object]:
        """Returns all registered state slices keyed by slice name."""
        st = self.state
        return {
            "GameProcessSlice": st.process,
            "LocationState": st.location,
            "ShipState": st.ship,
            "SystemExplorationState": st.exploration,
        }

    def apply(self, event: object) -> GameState:
        """Ingests one hydrated event and notifies subscribers if state changed."""
        prev_state = self._get_game_state.get_game_state()
        prev_seq = prev_state.sequence
        updated = self._apply_event.apply_event(event)
        if self._observer is not None:
            from ed_rules import DecisionObserver, evaluate_rules

            from ed_state_client.core.domain.policies import (
                STATE_CLIENT_RULES,
                StateTransitionContext,
            )

            if isinstance(self._observer, DecisionObserver):
                ctx = StateTransitionContext(current=prev_state, updated=updated, prev_seq=prev_seq)
                evaluate_rules(ctx, STATE_CLIENT_RULES, observer=self._observer)
        if updated.sequence != prev_seq:
            for callback in tuple(self._subscribers):
                callback(updated)
        return updated

    def hydrate(self, events: Iterable[object]) -> GameState:
        """Replays an ordered sequence of startup/snapshot events and returns final state."""
        latest = self.state
        for event in events:
            latest = self.apply(event)
        return latest

    def subscribe(self, callback: StateCallback) -> Callable[[], None]:
        """Registers a synchronous change observer and returns an idempotent unsubscribe handle."""
        if callback not in self._subscribers:
            self._subscribers.append(callback)

        def _unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return _unsubscribe
