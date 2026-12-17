"""Unit tests for GameProcessSlice control-plane reduction in ed-state-client (ADR 0010)."""

from __future__ import annotations

from dataclasses import dataclass

from ed_state_client import GameProcessSlice, create_state_client


@dataclass(frozen=True)
class GameProcessEvent:
    """Structural stand-in matching ed_client_core.GameProcessEvent."""

    state: str
    is_running: bool
    pid: int | None = None
    process_name: str | None = None
    exit_reason: str | None = None


def test_game_process_slice_defaults_and_transitions() -> None:
    """EdStateClient updates state.process on GameProcessEvent and ignores duplicates."""
    client = create_state_client()
    assert client.state.process == GameProcessSlice(
        state="STOPPED",
        is_running=False,
        pid=None,
        process_name=None,
        exit_reason=None,
    )
    assert client.state.sequence == 0

    launched = GameProcessEvent(
        state="RUNNING_ACTIVE",
        is_running=True,
        pid=20119,
        process_name="EliteDangerous64.exe",
        exit_reason=None,
    )
    s1 = client.apply(launched)
    assert s1.process.state == "RUNNING_ACTIVE"
    assert s1.process.is_running is True
    assert s1.process.pid == 20119
    assert s1.process.process_name == "EliteDangerous64.exe"
    assert s1.sequence == 1

    # Identical duplicate does not bump sequence
    s1_dup = client.apply(launched)
    assert s1_dup is s1
    assert s1_dup.sequence == 1

    # Crash / force-kill updates process slice
    crashed = GameProcessEvent(
        state="STOPPED_CRASH_OR_KILL",
        is_running=False,
        pid=None,
        process_name=None,
        exit_reason="crash_or_force_kill",
    )
    s2 = client.apply(crashed)
    assert s2.process.state == "STOPPED_CRASH_OR_KILL"
    assert s2.process.is_running is False
    assert s2.process.pid is None
    assert s2.process.exit_reason == "crash_or_force_kill"
    assert s2.sequence == 2
