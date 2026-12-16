---
title: "ADR 0009: Runtime Hexagonal State Engine, CQRS Ports & `EdStateClient` Facade Architecture"
status: "Proposed"
tags: ["adr", "architecture", "hexagonal", "state-engine", "facade", "cqrs", "runtime"]
created_at: "2026-12-16"
last_updated_at: "2026-12-16"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0005_reducer_authoring_recipe_and_shape_selection_protocol.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "0006_ed_mutex_resolver_pipeline_architecture.md"
    - "0008_ed_reducer_compiler_and_yaml_registry_architecture.md"
---

# ADR 0009: Runtime Hexagonal State Engine, CQRS Ports & `EdStateClient` Facade Architecture

## 1. Context & Problem Statement

All five build-time derivation pipelines (ADRs 0003–0007) and the Layer 3 YAML Reducer Compiler (ADR 0008) are now complete on `main`, producing compiled, strictly typed slice reducers (`LocationState`/`reduce_location`, `ShipState`/`reduce_ship`) and the verified bitmask switchboard (`mutex_groups.py`).

However, [`src/ed_state_client/`](../../src/ed_state_client/) still contains only the untouched `python-hexagonal-template` health-check scaffold. Consumers (`ed-fleet-client`, CLI dashboards, integration tests) need a clean, ergonomic, strictly hexagonal runtime facade (`EdStateClient`) that:

1. Accepts hydrated `ed-models` events (one at a time or via cold-start batch hydration),
2. Reduces them deterministically through the compiled slice reducers into an immutable `GameState` aggregate,
3. Exposes read-only queries (`client.state`, `client.location`, `client.ship`) and change notifications, and
4. Satisfies all 28 automated hexagonal compliance tests in [`tests/architecture/test_boundaries.py`](../../tests/architecture/test_boundaries.py) and all 6 `.importlinter` contracts without weakening a single boundary rule.

---

## 2. Architectural Decisions

### 2.1 Immutable `GameState` Aggregate in `core/domain/`
- Define `GameState` as a frozen `@dataclass(frozen=True)` in `src/ed_state_client/core/domain/game_state.py` composing the compiled slice dataclasses (`location: LocationState`, `ship: ShipState`, plus `sequence: int = 0` monotonic event counter).
- Define pure function `reduce_game_state(state: GameState, event: object) -> GameState` in `core/domain/game_state.py` that delegates to `reduce_location` and `reduce_ship`, incrementing `sequence` only when at least one slice actually changed (or returning the exact same `GameState` instance when no slice matched).
- `GameState` includes `__post_init__` self-validation (`sequence >= 0`), satisfying `test_domain_entities_are_self_validating`.

### 2.2 Stateless Use Cases + Driven `StateStorePort` (Strict Hexagonal Compliance)
Because `tests/architecture/test_boundaries.py` enforces **stateless use-case interactors** (`test_use_cases_are_stateless_interactors`) and **CQRS driving port cohesion** (`test_driving_ports_cqrs_and_use_case_cohesion`):

- **Driven Port (`core/ports/driven/state_store_port.py`):** `StateStorePort(DrivenPort)` with `load() -> GameState` and `save(state: GameState) -> None`.
- **Driven Adapter (`adapters/driven/in_memory_state_store.py`):** `InMemoryStateStoreAdapter` holding the current `GameState` reference in memory (swappable later for a persistent or thread-safe store without touching core logic).
- **CQRS Driving Ports (`core/ports/driving/`):**
  - `ApplyEventPort(DrivingPort)` *(Command)*: `execute(event: object) -> GameState`
  - `GetGameStatePort(DrivingPort)` *(Query)*: `execute() -> GameState`
- **Stateless Use Cases (`core/use_cases/`):**
  - `ApplyEventUseCase`: injects `StateStorePort`, loads current state, runs pure `reduce_game_state(current, event)`, saves if changed, returns `GameState`.
  - `GetGameStateUseCase`: injects `StateStorePort`, returns `store.load()`.

### 2.3 Public Driving Facade (`EdStateClient`) & Composition Root (`Container`)
- **Driving Adapter (`adapters/driving/state_client.py`):** `EdStateClient` wraps the two CQRS driving ports (`ApplyEventPort`, `GetGameStatePort`) and provides an ergonomic, developer-friendly API:
  - `client.apply(event: object) -> GameState` (ingest single hydrated `ed-models` event)
  - `client.hydrate(events: Iterable[object]) -> GameState` (cold-start ordered replay)
  - `client.state -> GameState` (current immutable snapshot)
  - `client.location -> LocationState` & `client.ship -> ShipState` (typed slice accessors)
  - `client.subscribe(callback: Callable[[GameState], None]) -> Callable[[], None]` (optional synchronous observer invoked only when `state` actually changes; returns an unsubscribe callable)
- **Composition Root (`bootstrap/container.py`):** `StateClientContainer` + convenience factory `create_state_client() -> EdStateClient` re-exported from `src/ed_state_client/__init__.py`.
- **Zero transport/network coupling in Phase 1:** `EdStateClient` is transport-agnostic — callers (`ed-event-client`, replay harnesses, unit tests) push hydrated `ed-models` objects into `client.apply(event)` / `client.hydrate(events)`. Live SSE/HTTP adapters can wrap `EdStateClient` later without modifying `core/`.

---

## 3. Consequences

### Positive
- Passes all 28 existing hexagonal boundary tests (`test_boundaries.py`), all 6 `.importlinter` contracts, and `mypy --strict` with zero rule exceptions.
- Gives `ed-fleet-client` and `ed-integration-smoke` an immediately usable, 100% deterministic, zero-I/O `EdStateClient` backed by our compiled `LocationState` and `ShipState` reducers.
- Adding future compiled slices (`status.yaml`, `combat_target.yaml`, `cargo.yaml`, `commander.yaml`) requires only adding the slice field to `GameState` and one line in `reduce_game_state()`.

### Trade-Offs
- Keeping `ApplyEventUseCase` and `GetGameStateUseCase` stateless adds a thin `InMemoryStateStoreAdapter` indirection, which is minimal (~25 lines) and enables trivial swap-in of snapshot persistence or test doubles.

---

## 4. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0005: The 6-Step Reducer Authoring Recipe](../rfcs/0005_reducer_authoring_recipe_and_shape_selection_protocol.md)
- [ADR 0008: Layer 3 Reducer Compiler & Declarative YAML Registry](0008_ed_reducer_compiler_and_yaml_registry_architecture.md)
- [SDD 0008: Runtime State Engine & `EdStateClient` Facade Implementation Design](../designs/0008_runtime_state_engine_and_facade_sdd.md)
