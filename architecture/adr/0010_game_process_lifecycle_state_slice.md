---
title: "ADR 0010: Host Game Process Lifecycle State Slice (`GameProcessSlice`)"
status: "Accepted"
tags: ["adr", "architecture", "ed-state-client", "game-process", "state-engine"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
traceability:
  rfcs:
    - "https://github.com/mnaatjes/ed-telemetry/blob/main/architecture/rfcs/0001_game_process_monitor_and_cross_fleet_lifecycle_contract.md"
  designs:
    - "../designs/0009_game_process_state_slice_design.md"
---

# ADR 0010: Host Game Process Lifecycle State Slice (`GameProcessSlice`)

## 1. Context and Problem Statement

`ed-telemetry` `v1.2.0+`, `ed-client-core` `v0.2.0`, and `ed-event-client` `v0.2.0` now emit and dispatch `GameProcessEvent` control-plane frames whenever `EliteDangerous64.exe` starts, goes idle, exits cleanly, or crashes/is force-killed.

In `ed-state-client`, `GameState` aggregates compiled game-data slices (`location`, `ship`). Because `GameProcessEvent` is a host/daemon control-plane DTO rather than a Frontier `ed-models` journal event, it does not belong in the Layer 3 YAML reducer compiler (`rules/reducers/*.yaml`). However, downstream consumers reading `client.state` need a single authoritative place to inspect whether the game client is currently running and why it last stopped.

---

## 2. Decision

1. **Add Immutable `GameProcessSlice` to `GameState` (`core/domain/game_state.py`):**
   - Fields: `state: str = "STOPPED"`, `is_running: bool = False`, `pid: int | None = None`, `process_name: str | None = None`, `exit_reason: str | None = None`.
   - Attach `process: GameProcessSlice = field(default_factory=GameProcessSlice)` on `GameState` and re-export `GameProcessSlice` from `ed_state_client.__init__`.
2. **Pure Structural Reduction in `reduce_game_state()`:**
   - Match incoming `GameProcessEvent` instances structurally (`type(event).__name__ == "GameProcessEvent"`) so `core/domain/` retains zero external runtime dependencies.
   - Update `state.process` and increment `state.sequence` whenever any field changes; preserve `state.location` and `state.ship` on exit so dashboards continue displaying the Commander's last known system and ship.

---

## 3. Consequences

- Consumers (`ed-integration-smoke`, overlays, dashboards) can feed `GameProcessEvent` directly into `state_client.apply_event(event)` and read `state_client.state.process.is_running` / `.state` / `.exit_reason`.
- `core/domain/` remains 100% pure with zero imports from `ed-client-core` or `ed-event-client`.
- Layer 3 YAML reducer compiler invariants (`INV-RED-01`–`INV-RED-06`) remain untouched.
