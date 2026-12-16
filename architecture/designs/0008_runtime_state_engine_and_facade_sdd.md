---
title: "SDD 0008: Runtime Hexagonal State Engine & `EdStateClient` Facade Implementation Design"
tags: ["sdd", "architecture", "hexagonal", "state-engine", "facade", "runtime"]
created_at: "2026-12-16"
last_updated_at: "2026-12-16"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0005_reducer_authoring_recipe_and_shape_selection_protocol.md"
  adrs:
    - "../adr/0008_ed_reducer_compiler_and_yaml_registry_architecture.md"
    - "../adr/0009_runtime_state_engine_and_facade_architecture.md"
---

# SDD 0008: Runtime Hexagonal State Engine & `EdStateClient` Facade Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the exact runtime modules, hexagonal port contracts, stateless CQRS use cases, in-memory state store adapter, public `EdStateClient` facade, composition root factory (`create_state_client()`), and end-to-end unit tests for `src/ed_state_client/`.

---

## 2. Module Topology (`src/ed_state_client/`)

```text
src/ed_state_client/
├── __init__.py                              # Public API exports: EdStateClient, GameState, LocationState, ShipState, create_state_client
├── _generated/
│   ├── mutex_groups.py                      # Pipeline 4 (existing)
│   └── reducers/                            # Layer 3 compiled reducers (existing)
│       ├── location.py
│       └── ship.py
├── core/
│   ├── domain/
│   │   ├── exceptions.py                    # DomainError base (existing)
│   │   ├── health.py                        # Existing template health entity
│   │   └── game_state.py                    # GameState aggregate + pure reduce_game_state(state, event)
│   ├── ports/
│   │   ├── driven/
│   │   │   ├── probe_port.py                # Existing template port
│   │   │   └── state_store_port.py          # StateStorePort(DrivenPort): load() / save()
│   │   └── driving/
│   │       ├── health_port.py               # Existing template port
│   │       └── state_port.py                # ApplyEventPort(DrivingPort) & GetGameStatePort(DrivingPort)
│   └── use_cases/
│       ├── check_health.py                  # Existing template use case
│       ├── apply_event.py                   # ApplyEventUseCase (stateless command interactor)
│       └── get_game_state.py                # GetGameStateUseCase (stateless query interactor)
├── adapters/
│   ├── driven/
│   │   ├── system_probe.py                  # Existing template adapter
│   │   └── in_memory_state_store.py         # InMemoryStateStoreAdapter(StateStorePort)
│   └── driving/
│       ├── cli_health.py                    # Existing template adapter
│       └── state_client.py                  # EdStateClient driving facade (apply, hydrate, state, location, ship, subscribe)
└── bootstrap/
    └── container.py                         # Container + create_state_client() composition root factory
```

---

## 3. Component Contracts

### 3.1 `core/domain/game_state.py`
- **`GameState` (`@dataclass(frozen=True)`):**
  - `location: LocationState = LocationState()`
  - `ship: ShipState = ShipState()`
  - `sequence: int = 0`
  - `__post_init__`: raises `DomainError` if `self.sequence < 0`.
- **`reduce_game_state(state: GameState, event: object) -> GameState`:**
  - Runs `new_location = reduce_location(state.location, event)` and `new_ship = reduce_ship(state.ship, event)`.
  - If `new_location is state.location and new_ship is state.ship`, returns `state` unchanged (zero allocation, `sequence` unchanged).
  - Otherwise returns `GameState(location=new_location, ship=new_ship, sequence=state.sequence + 1)`.

### 3.2 Ports & Stateless Use Cases
- **`StateStorePort(DrivenPort)`:** `load() -> GameState`, `save(state: GameState) -> None`.
- **`ApplyEventPort(DrivingPort)`:** `execute(event: object) -> GameState`.
- **`GetGameStatePort(DrivingPort)`:** `execute() -> GameState`.
- **`ApplyEventUseCase`:** Stores only `self._store: StateStorePort`. `execute(event)` loads `current`, computes `updated = reduce_game_state(current, event)`, saves `updated` if `updated is not current`, and returns `updated`.
- **`GetGameStateUseCase`:** Stores only `self._store: StateStorePort`. `execute()` returns `self._store.load()`.

### 3.3 `adapters/driving/state_client.py` (`EdStateClient`)
- Constructor accepts `apply_event: ApplyEventPort` and `get_game_state: GetGameStatePort`.
- Public API:
  - `state` property -> `GameState`
  - `location` property -> `LocationState`
  - `ship` property -> `ShipState`
  - `apply(event: object) -> GameState` -> invokes `apply_event.execute(event)`; if `new_state.sequence != prev_seq`, notifies registered subscribers.
  - `hydrate(events: Iterable[object]) -> GameState` -> iterates events in order, calling `apply(event)` and returning the final `GameState`.
  - `subscribe(callback: Callable[[GameState], None]) -> Callable[[], None]` -> registers observer and returns idempotent unsubscribe function.

### 3.4 `bootstrap/container.py` & `__init__.py`
- `Container.build_state_client(initial_state: GameState | None = None) -> EdStateClient` wires `InMemoryStateStoreAdapter` -> `ApplyEventUseCase` & `GetGameStateUseCase` -> `EdStateClient`.
- Top-level `create_state_client(initial_state: GameState | None = None) -> EdStateClient` re-exported from `ed_state_client`.

---

## 4. Verification Plan

1. `tests/unit/test_state_client_facade.py`:
   - Cold-start `hydrate([LoadGame, Loadout, Location])` populates both `client.ship` and `client.location` with exact `sequence == 3`.
   - Live `apply(...)` updates slices, increments `sequence`, and notifies subscribers only when state changes (homonym `ShipTargeted` triggers `0` notifications and `0` sequence increments).
   - `unsubscribe()` stops further callbacks cleanly.
   - Lifecycle resets (`Docked` -> `Undocked` -> `FSDJump`, `ShipyardSwap`) clear expected fields.
   - `GameState(sequence=-1)` raises `DomainError` (self-validation).
2. `uv run python scripts/verify.py`: All 28 hexagonal boundary tests, all 6 `.importlinter` contracts, `mypy --strict src/`, all 6 auto-discovered CLI drift checks, and pre-commit hooks pass cleanly.
3. All 5 GitHub Actions PR status checks pass on PR #11.
