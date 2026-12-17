---
title: "SDD 0009: `GameProcessSlice` State Engine Design (`ed-state-client`)"
tags: ["sdd", "architecture", "ed-state-client", "game-process", "state-engine"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
traceability:
  adrs:
    - "../adr/0010_game_process_lifecycle_state_slice.md"
---

# SDD 0009: `GameProcessSlice` State Engine Design (`ed-state-client`)

## 1. Executive Summary

Specifies the immutable `GameProcessSlice` domain value object, its reduction rule in `reduce_game_state()`, top-level export, and unit tests in `ed-state-client`.

---

## 2. Module Changes

1. **`src/ed_state_client/core/domain/game_state.py`:**
   - Add `@dataclass(frozen=True) class GameProcessSlice`:
     - `state: str = "STOPPED"`
     - `is_running: bool = False`
     - `pid: int | None = None`
     - `process_name: str | None = None`
     - `exit_reason: str | None = None`
     - `__post_init__` guard validating `state` is non-empty and `pid > 0` when set.
   - Add `process: GameProcessSlice = field(default_factory=GameProcessSlice)` to `GameState`.
   - Add `_reduce_game_process(current: GameProcessSlice, event: object) -> GameProcessSlice` invoked inside `reduce_game_state()`.
2. **`src/ed_state_client/__init__.py`:**
   - Export `GameProcessSlice` in `__all__`.

---

## 3. Verification Plan (`tests/unit/test_game_process_state_slice.py`)

1. Initial `GameState().process` defaults to `state="STOPPED"`, `is_running=False`.
2. Applying `GameProcessEvent` (`RUNNING_ACTIVE` -> `STOPPED_CLEAN` -> `STOPPED_CRASH_OR_KILL`) updates `state.process` and increments `sequence`.
3. Duplicate identical `GameProcessEvent` returns the exact same `GameState` instance without incrementing `sequence`.
4. Existing `location` and `ship` slices are preserved when `GameProcessEvent` transitions to stopped.
5. All quality gates (`pytest`, `ruff`, `mypy`, `lint-imports`) pass.
