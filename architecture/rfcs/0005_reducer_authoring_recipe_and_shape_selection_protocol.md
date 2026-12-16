---
title: "RFC 0005: The 6-Step Reducer Authoring Recipe & Shape Selection Protocol"
tags: ["rfc", "architecture", "reducers", "state-projection", "hitl", "derivation-pipeline"]
created_at: "2026-12-16"
last_updated_at: "2026-12-16"
traceability:
  rfcs:
    - "0001_ed_state_client_deterministic_derivation_architecture.md"
    - "0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "0004_primary_overrides_semantic_curation_and_hitl_governance.md"
  adrs:
    - "../adr/0003_ed_schema_catalog_pipeline_architecture.md"
    - "../adr/0004_ed_corpus_miner_pipeline_architecture.md"
    - "../adr/0005_ed_fidelity_matrix_pipeline_architecture.md"
    - "../adr/0006_ed_mutex_resolver_pipeline_architecture.md"
    - "../adr/0007_ed_hydration_mapper_pipeline_architecture.md"
---

# RFC 0005: The 6-Step Reducer Authoring Recipe & Shape Selection Protocol

## 1. Plain-Language Summary

A **Reducer** is a pure "scoreboard keeper" watching a live stream of hydrated `ed-models` events one at a time:

$$\text{new\_state} = \text{reduce}(\text{current\_state},\ \text{incoming\_event})$$

Reducers do **not** search backward through lists of events. Instead, each reducer owns one developer-chosen semantic **State Slice** (for example, `ShipState`, `LocationState`, `CombatTargetState`, or `ExobiologyState`), listens **only** to an explicit allowlist of incoming event shapes (`isinstance(event, ...)`), and returns an updated immutable slice whenever a matching shape arrives.

This RFC standardizes the repeatable **6-step recipe** for translating the derived artifacts produced by Pipelines 1–5 (`data/derived/` + `docs/reference/derived/` + `src/ed_state_client/_generated/mutex_groups.py`) and Human-in-the-Loop (HITL) decisions into clean, unit-tested runtime reducers in `src/ed_state_client/core/`.

---

## 2. Ingredients List (Pipeline Outputs Consumed)

Before authoring a reducer, all five build-time derivation pipelines provide the verified evidence needed — zero guesswork required:

| Ingredient (Derived Artifact) | Produced By | What It Gives the Reducer Author |
| :--- | :--- | :--- |
| [`ed_schema_catalog.md`](../../docs/reference/derived/ed_schema_catalog.md) / [`schema_catalog.json`](../../data/derived/ed_schema_catalog/schema_catalog.json) | Pipeline 1 (`ed-schema-catalog`) | Exact `ed-models` class names, field types (`T` vs. `T \| None`), `StatusFlags` bit indices, and domain module buckets (`events.startup.*`, `events.travel.*`, `events.combat.*`, etc.). |
| [`ed_corpus_miner_summary.md`](../../docs/reference/derived/ed_corpus_miner_summary.md) / [`empirical_profile.json`](../../data/derived/ed_corpus_miner/empirical_profile.json) | Pipeline 2 (`ed-corpus-miner`) | Real-world event cadence, median inter-arrival times, and actual non-null field presence rates (separated between journal events and companion snapshots). |
| [`canonical_property_map.md`](../../docs/reference/derived/canonical_property_map.md) & [`ed_fidelity_matrix_review.md`](../../docs/reference/derived/ed_fidelity_matrix_review.md) | Pipeline 3 (`ed-fidelity-matrix`) | Ranked primary vs. fallback candidate writer models per property, surfacing contested fields and homonyms for HITL review. |
| [`src/ed_state_client/_generated/mutex_groups.py`](../../src/ed_state_client/_generated/mutex_groups.py) | Pipeline 4 (`ed-mutex-resolver`) | Pre-wired, empirically verified bitmask switchboard (`STATUS_FLAGS_CLEAR_MASKS`, `STATUS_FLAGS2_CLEAR_MASKS`) for mutually exclusive flags. |
| [`snapshot_hydration_map.md`](../../docs/reference/derived/snapshot_hydration_map.md) / [`snapshot_hydration_map.json`](../../data/derived/ed_hydration_mapper/snapshot_hydration_map.json) | Pipeline 5 (`ed-hydration-mapper`) | Deterministic cold-start companion file order (`Status.json`, `Cargo.json`, etc.) and lifecycle reset boundaries (`Undocked`, `FSDJump`, `Died`, `ShipyardSwap`, `Shutdown`). |

---

## 3. End-to-End 6-Step Reducer Recipe Flow

```mermaid
flowchart TD
    S1["Step 1: Define Semantic Scoreboard (HITL)\nPick 1 cohesive State Slice & its fields\n(e.g., ShipState: ship_type, ship_id, hull_health, fuel_main)"]
    S2["Step 2: Pull Candidate Shapes & Types\nRead canonical_property_map.md & schema_catalog.json\n(types, nullability, events.<bucket>.* module paths)"]
    S3["Step 3: Apply 4-Step Shape Cutoff & Curate Overrides (HITL)\nDrop homonyms & passive noise -> keep 2-5 allowlisted shapes\nRecord [mapped_state_paths] + [primary_overrides] in overrides.toml"]
    S4["Step 4: Wire Hydration & Lifecycle Resets\nRead snapshot_hydration_map.md\n(cold-start companion file + reset events that wipe slice)"]
    S5["Step 5: Wire Mutex Switchboard (if Flag-Driven)\nImport STATUS_FLAGS_CLEAR_MASKS / STATUS_FLAGS2_CLEAR_MASKS\nfrom ed_state_client._generated.mutex_groups"]
    S6["Step 6: Implement Pure Reducer & 4 Unit Tests\nFrozen @dataclass slice + reduce(state, event)\nTests: Startup, Transition, Homonym Ignore, Lifecycle Reset"]

    S1 --> S2 --> S3 --> S4 --> S5 --> S6
```

---

## 4. The 4-Step Shape Cutoff Decision Tree (Step 3 Detail)

When a property has 10–46 candidate models in `canonical_property_map.md`, apply this decision tree to every candidate to keep the reducer allowlist tight (typically **2–5 shapes per slice**):

```mermaid
flowchart TD
    IN["Candidate ed-models Class\n(from canonical_property_map.md)"] --> Q1{"1. Entity Match (HITL):\nDescribes SAME entity\nas this State Slice?"}
    Q1 -- "No (Homonym,\ne.g., ShipTargeted.Ship\nfor ShipState)" --> CUT1["CUT OFF\n(Route to its own slice)"]
    Q1 -- "Yes" --> Q2{"2. Authoritative Role:\nStartup (events.startup.*),\nState Transition, or\nCompanion Snapshot?"}
    Q2 -- "Yes" --> INC1["INCLUDE\n(Primary / Essential Fallback)"]
    Q2 -- "No (Passive echo,\ne.g., Shipyard, Market)" --> Q3{"3. Freshness / Gap-Fill:\nFires faster than included shapes\nAND field_presence_rate >= 0.80?"}
    Q3 -- "Yes (e.g., StatusTelemetry\n4s fuel updates)" --> INC2["INCLUDE\n(High-Freshness Updater)"]
    Q3 -- "No" --> Q4{"4. Lifecycle Reset:\nListed in snapshot_hydration_map.md\nas clearing this slice?"}
    Q4 -- "Yes (e.g., Died,\nUndocked, ShipyardSwap)" --> INC3["INCLUDE\n(Reset Handler)"]
    Q4 -- "No" --> CUT2["CUT OFF\n(Redundant noise)"]
```

---

## 5. Step-by-Step Procedure & Worked Example (`ShipState`)

### Step 1 — Define the Semantic Scoreboard (HITL)
Choose one cohesive concept and list the exact fields consumers need:
- **Slice:** `ShipState` (the player's currently active vessel).
- **Fields:** `ship_type: str | None`, `ship_id: int | None`, `ship_name: str | None`, `hull_health: float | None`, `fuel_main: float | None`, `fuel_reservoir: float | None`.

### Step 2 — Pull Candidate Shapes & Types
Inspect [`canonical_property_map.md`](../../docs/reference/derived/canonical_property_map.md) and [`schema_catalog.json`](../../data/derived/ed_schema_catalog/schema_catalog.json) for each field:
- `Ship`: `13` candidates (`Loadout` in `events.startup.*`, `LoadGame` in `events.startup.*`, `ShipTargeted` in `events.combat.*`, plus outfitting events).
- `Health`: `HullDamage` (`events.combat.*`), `AfmuRepairs`, `StatusTelemetry`.
- `FuelMain` / `FuelReservoir`: `StatusTelemetry` (`status_telemetry`, `0.996` presence), `ReservoirReplenished` (`events.other.*`).

### Step 3 — Filter Homonyms, Cut Off Noise, and Curate Overrides
1. **Homonym rejected:** `ShipTargeted` (`events.combat.*`) describes the *enemy* ship, not the player's ship -> **CUT OFF** (belongs in `CombatTargetState`).
2. **Allowlisted shapes kept:**
   - Startup: `LoadGame`, `Loadout`
   - Live transitions: `HullDamage`, `ReservoirReplenished`, `SetUserShipName`
   - High-freshness telemetry: `StatusTelemetry` (4Hz live fuel updates)
3. **Register in [`overrides.toml`](../../tools/ed-fidelity-matrix/rules/overrides.toml):**
   - Add `Ship = "Loadout"` under `[primary_overrides]` (because math ranked `ShipTargeted` higher).
   - Add `Ship = "ship.ship_type"`, `ShipID = "ship.ship_id"`, `FuelMain = "ship.fuel_main"` under `[mapped_state_paths]` (shrinking `unmapped_properties` in CI).
   - Run `uv run ed-fidelity-matrix build` to verify schema validity and regenerate the matrix.

### Step 4 — Wire Startup Hydration & Lifecycle Resets
Consult [`snapshot_hydration_map.md`](../../docs/reference/derived/snapshot_hydration_map.md):
- **Cold-start:** `Status` (priority `10`) populates live fuel; `LoadGame` / `Loadout` populate ship identity.
- **Lifecycle resets:** `ShipyardSwap` clears prior ship `cargo`, `combat_target`, and `modules` so stale hull/fuel values never carry over to a swapped vessel.

### Step 5 — Wire Mutex Switchboard Rules (If Flag-Driven)
For slices touching `StatusFlags` or `StatusFlags2` (such as `StatusState` / flight regime), import `STATUS_FLAGS_CLEAR_MASKS` and `STATUS_FLAGS2_CLEAR_MASKS` directly from `ed_state_client._generated.mutex_groups` instead of hand-coding bit math.

### Step 6 — Implement the Pure Reducer & 4 Mandatory Unit Tests
1. Define the immutable `@dataclass(frozen=True)` slice in `src/ed_state_client/core/domain/`.
2. Write a pure function `reduce_<slice>(state: SliceState, event: object) -> SliceState` dispatching on the allowlisted `ed-models` classes via `isinstance(...)` and returning `dataclasses.replace(...)`.
3. Every reducer PR **must** include 4 standard unit test cases:
   - **Test 1 (Cold-Start / Startup):** Startup event (`LoadGame` / `Loadout`) or companion snapshot populates initial fields cleanly.
   - **Test 2 (Live Transition):** Gameplay transition (`HullDamage`, `StatusTelemetry`, `FSDJump`) updates targeted fields while preserving untouched fields.
   - **Test 3 (Homonym / Isolation):** Unrelated or homonymous events (`ShipTargeted` sent to `ShipReducer`) return the exact prior state object unchanged (`new_state is old_state`).
   - **Test 4 (Lifecycle Reset):** Declared reset events (`ShipyardSwap`, `Died`, `Undocked`) clear every transient field specified in `snapshot_hydration_map.md`.

---

## 6. Architectural Invariants Preserved

1. **Zero Runtime Pipeline Coupling (`INV-BND-01`):** Reducers never import `tools/*` or read `data/derived/*.json` at runtime; only `_generated/mutex_groups.py` is imported.
2. **Allowlist Safety:** Because every reducer checks explicit `isinstance(event, ...)` shapes, an unrecognized future Frontier event or homonym can never silently overwrite state.
3. **Auditable Coverage:** Updating `[mapped_state_paths]` in `rules/overrides.toml` as each slice is built turns `ed_fidelity_matrix_review.md` into a live, CI-verified reducer coverage ledger.
