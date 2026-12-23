"""Unit tests for ed-rules integration in ed-state-client."""

from __future__ import annotations

from dataclasses import dataclass

from ed_rules import Decision

from ed_state_client.core.domain.game_state import GameState
from ed_state_client.core.use_cases.apply_event import ProcessEventUseCase


@dataclass(frozen=True)
class GameProcessEvent:
    state: str
    is_running: bool
    pid: int | None = None


class _FakeStore:
    def __init__(self, initial: GameState) -> None:
        self._state = initial

    def load_state(self) -> GameState:
        return self._state

    def save_state(self, state: GameState) -> None:
        self._state = state


class _FakeObserver:
    def __init__(self) -> None:
        self.decisions: list[Decision] = []

    def on_decision(self, decision: Decision) -> None:
        self.decisions.append(decision)


def test_process_event_emits_state_client_decisions() -> None:
    store = _FakeStore(GameState())
    observer = _FakeObserver()
    uc = ProcessEventUseCase(store, observer=observer)  # type: ignore[arg-type]

    uc.apply_event(GameProcessEvent(state="running", is_running=True, pid=123))

    assert len(observer.decisions) == 2
    by_policy = {d.policy: d for d in observer.decisions}
    assert by_policy["ed_state_client.apply_event_updated_is_not_current"].matched is True
    assert by_policy["ed_state_client.apply_updated_sequence_prev_seq"].matched is True
