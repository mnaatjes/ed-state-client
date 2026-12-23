"""Stateless command use case for applying hydrated telemetry events to GameState."""

from __future__ import annotations

from ed_rules import DecisionObserver, evaluate_rules

from ..domain.exceptions import DomainValidationError
from ..domain.game_state import GameState, reduce_game_state
from ..domain.policies import STATE_CLIENT_RULES, StateTransitionContext
from ..ports.driven.state_store_port import StateStorePort
from ..ports.driving.state_port import ApplyEventPort


class ProcessEventUseCase(ApplyEventPort):
    """Stateless command interactor orchestrating pure domain reduction and store persistence."""

    def __init__(
        self,
        state_store: StateStorePort,
        *,
        observer: DecisionObserver | None = None,
    ) -> None:
        self._state_store = state_store
        self._observer = observer

    def apply_event(self, event: object) -> GameState:
        """Loads current GameState, reduces event purely, saves if changed, and returns state."""
        if isinstance(event, (dict, str, bytes, list)):
            raise DomainValidationError(
                "apply_event() requires a hydrated ed_models or GameProcessEvent instance, "
                f"got {type(event).__name__}"
            )
        current = self._state_store.load_state()
        updated = reduce_game_state(current, event)
        if self._observer is not None:
            ctx = StateTransitionContext(
                current=current, updated=updated, prev_seq=current.sequence
            )
            evaluate_rules(ctx, STATE_CLIENT_RULES, observer=self._observer)
        if updated is not current:
            self._state_store.save_state(updated)
        return updated
