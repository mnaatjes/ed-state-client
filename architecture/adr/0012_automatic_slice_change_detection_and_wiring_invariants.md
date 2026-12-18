---
title: "ADR-0012: Automatic Slice Change Detection and Wiring Invariants"
tags: ["adr", "ed-state-client", "invariants", "game-state", "reducer-compiler"]
created_at: "2026-12-18"
last_updated_at: "2026-12-18"
---

# ADR-0012: Automatic Slice Change Detection and Wiring Invariants

## Status

Accepted

## Context

In `v0.2.2`, `reduce_game_state()` (`src/ed_state_client/core/domain/game_state.py`) used a manual identity-check chain (`if new_location is state.location and new_ship is state.ship and new_process is state.process: return state`). When `exploration` (`SystemExplorationState`) was added to `GameState`, it was omitted from that manual guard—causing `FSSDiscoveryScan` updates to be silently discarded.

## Decision

1. **Automatic Slice Change Detection (`game_state.py`):** Replace the manual `is`-check chain in `reduce_game_state()` with a structural comparison (`candidate = GameState(..., sequence=state.sequence); if candidate == state: return state`). Any slice mutation automatically advances `sequence` and emits the new `GameState`.
2. **INV-COMP-05 (End-to-End Slice Mutation Invariant):** Add `test_inv_comp_05_exploration_slice_advances_game_state()` in `tests/architecture/test_reducer_compiler_invariants.py` verifying that an `FSSDiscoveryScan` event alone mutates `GameState.exploration` and increments `GameState.sequence`.
3. **Future Compiler Automation:** When `ed_reducer_compiler` generates `_generated/reducers/__init__.py`, it can emit a `GENERATED_SLICES` manifest so `GameState` wiring and `INV-COMP-04`/`INV-COMP-05` remain synchronized automatically.

## Consequences

- Eliminates the class of bugs where a newly added slice is silently dropped by `reduce_game_state()`.
- `FSSDiscoveryScan` (`BodyCount`, `NonBodyCount`, `Progress`) now updates `SystemExplorationState` reliably.
