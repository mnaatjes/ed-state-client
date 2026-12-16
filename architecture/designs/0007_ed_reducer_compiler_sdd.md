---
title: "SDD 0007: Layer 3 — `tools/ed-reducer-compiler/` Implementation Design"
tags: ["sdd", "architecture", "ed-reducer-compiler", "yaml-registry", "code-generation"]
created_at: "2026-12-16"
last_updated_at: "2026-12-16"
traceability:
  rfcs:
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0005_reducer_authoring_recipe_and_shape_selection_protocol.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0008_ed_reducer_compiler_and_yaml_registry_architecture.md"
---

# SDD 0007: Layer 3 — `tools/ed-reducer-compiler/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the package layout, YAML registry schema, Stage 1–4 compiler modules, generated Python code contract, architectural invariant tests, and our first two real-world compiled reducers (`location.yaml` -> `LocationState` / `reduce_location`, and `ship.yaml` -> `ShipState` / `reduce_ship`).

---

## 2. Package & Output Topology

```text
ed-state-client/
├── src/ed_state_client/
│   └── _generated/
│       ├── mutex_groups.py                  # Pipeline 4 (existing)
│       └── reducers/                        # Layer 3 compiled reducers (never hand-edited)
│           ├── __init__.py
│           ├── location.py                  # Compiled from rules/reducers/location.yaml
│           └── ship.py                      # Compiled from rules/reducers/ship.yaml
├── data/derived/ed_reducer_compiler/
│   └── reducer_manifest.json                # Tier-2 RFC 0002 provenance manifest
├── docs/reference/derived/
│   └── compiled_reducers.md                 # Tier-2 Markdown summary (DO NOT EDIT BY HAND)
├── tests/
│   ├── architecture/
│   │   └── test_reducer_compiler_invariants.py  # INV-RED-02, INV-RED-05, INV-RED-06 gates
│   └── unit/
│       └── test_generated_reducers.py       # 4-category RFC 0005 tests for Location & Ship
└── tools/ed-reducer-compiler/
    ├── pyproject.toml                       # Depends on pyyaml, rich; registers `ed-reducer-compile`
    ├── rules/
    │   └── reducers/
    │       ├── location.yaml                # Real-world Spec #1: LocationState
    │       └── ship.yaml                    # Real-world Spec #2: ShipState
    ├── src/ed_reducer_compiler/
    │   ├── __init__.py
    │   ├── models.py                        # Frozen IRs: FieldSpec, HandlerSpec, ResetSpec, ReducerSpec, ResolvedReducer, CompiledSuite
    │   ├── gate.py                          # Stage 1: Version lock, YAML parsing, filename==module_name check, SHA-256 fingerprinting
    │   ├── extractors/
    │   │   ├── __init__.py
    │   │   └── registry_loader.py           # Stage 2: Load schema_catalog models/fields/modules & snapshot_hydration_map resets
    │   ├── resolvers/
    │   │   ├── __init__.py
    │   │   └── spec_validator.py            # Stage 3: Enforce INV-RED-01 & INV-RED-05; resolve exact ed_models import paths
    │   ├── synthesizer.py                   # Stage 4: Pure (INV-UNI-03) Python/JSON/Markdown emitter + orphan & drift check
    │   └── cli.py                           # Stage 0: `uv run ed-reducer-compile build [--allow-main] | check | status`
    └── tests/
        ├── test_gate.py
        ├── test_validator.py
        └── test_synthesizer_and_cli.py
```

---

## 3. Declarative YAML Registry Schema (`rules/reducers/<slice>.yaml`)

### 3.1 Spec #1 — `rules/reducers/location.yaml`

```yaml
slice_name: LocationState
module_name: location
reducer_name: reduce_location
description: "Player's current star system, body, coordinates, and docked station identity."

fields:
  - name: star_system
    type: "str | None"
    default: null
  - name: system_address
    type: "int | None"
    default: null
  - name: body
    type: "str | None"
    default: null
  - name: body_id
    type: "int | None"
    default: null
  - name: station_name
    type: "str | None"
    default: null
  - name: market_id
    type: "int | None"
    default: null
  - name: docked
    type: "bool"
    default: false

handlers:
  - event: Location
    role: startup
    field_map:
      StarSystem: star_system
      SystemAddress: system_address
      Body: body
      BodyID: body_id
      Docked: docked
  - event: FSDJump
    role: transition
    field_map:
      StarSystem: star_system
      SystemAddress: system_address
      Body: body
      BodyID: body_id
    set_literals:
      docked: false
  - event: Docked
    role: transition
    field_map:
      StarSystem: star_system
      SystemAddress: system_address
      StationName: station_name
      MarketID: market_id
    set_literals:
      docked: true

resets:
  - event: Undocked
    clear_fields: [station_name, market_id]
    set_literals:
      docked: false
  - event: FSDJump
    clear_fields: [station_name, market_id]
  - event: Shutdown
    clear_fields: [station_name, market_id]
    set_literals:
      docked: false
```

### 3.2 Spec #2 — `rules/reducers/ship.yaml`

```yaml
slice_name: ShipState
module_name: ship
reducer_name: reduce_ship
description: "Player's active vessel identity, hull integrity, and live fuel levels (excludes ShipTargeted homonym)."

fields:
  - name: ship_type
    type: "str | None"
    default: null
  - name: ship_id
    type: "int | None"
    default: null
  - name: ship_name
    type: "str | None"
    default: null
  - name: ship_ident
    type: "str | None"
    default: null
  - name: hull_health
    type: "float | None"
    default: null
  - name: fuel_main
    type: "float | None"
    default: null
  - name: fuel_reservoir
    type: "float | None"
    default: null

handlers:
  - event: LoadGame
    role: startup
    field_map:
      Ship: ship_type
      ShipID: ship_id
  - event: Loadout
    role: startup
    field_map:
      Ship: ship_type
      ShipID: ship_id
      ShipName: ship_name
      ShipIdent: ship_ident
      HullHealth: hull_health
  - event: SetUserShipName
    role: transition
    field_map:
      Ship: ship_type
      ShipID: ship_id
      UserShipName: ship_name
      UserShipId: ship_ident
  - event: HullDamage
    role: transition
    field_map:
      Health: hull_health
  - event: ReservoirReplenished
    role: transition
    field_map:
      FuelMain: fuel_main
      FuelReservoir: fuel_reservoir
  - event: StatusTelemetry
    role: snapshot
    field_map:
      fuel_main: fuel_main
      fuel_reservoir: fuel_reservoir

resets:
  - event: ShipyardSwap
    clear_fields: [ship_type, ship_id, ship_name, ship_ident, hull_health, fuel_main, fuel_reservoir]
```

---

## 4. Compiled Python Output Contract (`_generated/reducers/<slice>.py`)

For each validated spec, Stage 4 (`synthesizer.py`) deterministically emits a pure, `ruff`-formatted, `mypy --strict` Python module:
- Header banner: `"""GENERATED BY \`uv run ed-reducer-compile build\` — DO NOT EDIT BY HAND."""`
- Exact imports resolved from `schema_catalog.json` (e.g., `from ed_models.core.domain.events.travel.fsd_jump import FSDJump`).
- Frozen `@dataclass(frozen=True)` slice class with typed defaults.
- Pure reducer function `def reduce_<slice>(state: <SliceState>, event: object) -> <SliceState>:` using `isinstance(event, ...)` branches:
  - Copies non-`None` mapped source attributes (`event.<SrcField>`), applies any `set_literals`, and clears any `clear_fields` back to their declared defaults.
  - Returns the exact original `state` object unchanged (`return state`) when an event does not match the allowlist (preserving object identity `new_state is old_state`).

---

## 5. Verification Plan

1. Add `ed_reducer_compiler` to `.importlinter` (`runtime_tools_isolation`) and `KNOWN_TOOLS_MODULES` in `tests/architecture/test_derivation_invariants.py`.
2. Add `ed-models` to root `pyproject.toml` runtime `[project.dependencies]` (if not already present) so `src/ed_state_client/_generated/reducers/*.py` imports `ed_models` cleanly in the runtime wheel.
3. Run `uv sync --all-extras --all-packages` -> `uv run ed-reducer-compile build` -> `uv run ed-reducer-compile check`.
4. Run `uv run pytest tools/ed-reducer-compiler/tests/ tests/unit/test_generated_reducers.py tests/architecture/`.
5. Run `uv run mypy --strict src/ tools/ed-reducer-compiler/src/` and `uv run python scripts/verify.py` (all 6 auto-discovered CLI drift checks + all architecture gates).
6. Confirm all 5 GitHub Actions PR status checks pass on PR #10.
