---
title: "SDD 0006: Pipeline 5 — `tools/ed-hydration-mapper/` Implementation Design"
tags: ["sdd", "architecture", "ed-hydration-mapper", "layer-2", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0007_ed_hydration_mapper_pipeline_architecture.md"
---

# SDD 0006: Pipeline 5 — `tools/ed-hydration-mapper/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the package layout, immutable IR models, Stage 1–4 modules, curated `rules/hydration_rules.toml` contract, Tier-2 output artifacts, and test plan for **Pipeline 5 (`tools/ed-hydration-mapper/`)**.

---

## 2. Package Layout (`tools/ed-hydration-mapper/`)

```text
tools/ed-hydration-mapper/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-hydration-map` CLI
├── rules/
│   └── hydration_rules.toml             # Curated Class-2 state slices, companion snapshots, and lifecycle reset rules
├── src/
│   └── ed_hydration_mapper/
│       ├── __init__.py
│       ├── models.py                    # Frozen IRs: SnapshotRuleSpec, LifecycleResetSpec, HydrationRules, ValidatedInputs, ExtractedHydration, ResolvedSnapshotMapping, ResolvedLifecycleReset, UncuratedTrigger, ResolvedHydrationMap
│       ├── gate.py                      # Stage 1: Lock root pyproject ed-models == schema_catalog, fingerprint Layer 1 JSONs + hydration_rules.toml, carry over source_evidence
│       ├── extractors/
│       │   ├── __init__.py
│       │   └── hydration_loader.py      # Stage 2: Load schema model categories + empirical snapshot_stats & snapshot_triggers
│       ├── resolvers/
│       │   ├── __init__.py
│       │   └── hydration_resolver.py    # Stage 3: Validate snapshots/triggers/resets/slices, sort cold-start order, overlay empirical counts, surface drift
│       ├── synthesizer.py               # Stage 4: Strictly pure JSON + Markdown emitter & offline check (INV-UNI-03)
│       └── cli.py                       # Stage 0: `uv run ed-hydration-map build [--allow-main] | check | status`
└── tests/
    ├── test_gate.py                     # Version lock, fingerprinting, TOML rules validation
    ├── test_resolver.py                 # Referential integrity (unknown model/slice rejection), cold-start ordering, empirical trigger overlay, unmapped snapshot detection
    └── test_synthesizer_and_cli.py      # Determinism, offline check drift detection, INV-UNI-06 non-main guard
```

---

## 3. Declarative Rules (`rules/hydration_rules.toml`)

- **`[state_slices]`:** Canonical registry of runtime state slice identifiers (e.g., `status`, `cargo`, `modules`, `nav_route`, `ship_locker`, `backpack`, `market`, `outfitting`, `shipyard`, `fc_materials`, `combat_target`, `station_context`).
- **`[snapshots.<ModelName>]`:** All 10 `ed-models` companion snapshots (`Status`, `Cargo`, `ModuleInfo`, `NavRoute`, `ShipLocker`, `Backpack`, `Market`, `Outfitting`, `Shipyard`, `FCMaterials`), each declaring:
  - `companion_file`: e.g., `"Status.json"`, `"Cargo.json"`, `"ModulesInfo.json"`, `"NavRoute.json"`.
  - `target_slice`: must exist in `[state_slices]`.
  - `hydration_priority`: integer controlling cold-start load order (`10`..`100`).
  - `trigger_events`: list of schema-valid Journal events that refresh/invalidate this snapshot.
- **`[lifecycle_resets.<EventName>]`:** Lifecycle boundary events (`LoadGame`, `Died`, `Shutdown`, `Resurrect`, `ShipyardSwap`, `Embark`, `Disembark`, `Undocked`, `FSDJump`, `LaunchSRV`, `DockSRV`, `NavRouteClear`), each declaring `clears_slices` and `rationale`.

---

## 4. Stage-by-Stage Specification

### Stage 1 — `gate.py`
1. Verifies root `pyproject.toml` `ed-models` pin == `schema_catalog.json` `upstream_versions["ed-models"]`.
2. Loads `empirical_profile.json` and verifies `source_evidence.corpus_cache` is present.
3. Parses `tools/ed-hydration-mapper/rules/hydration_rules.toml` into `HydrationRules`.
4. Fingerprints all 3 inputs and carries over `source_evidence`.

### Stage 2 — `extractors/hydration_loader.py`
- Extracts `all_models: frozenset[str]` and `snapshot_models: frozenset[str]` from `schema_catalog.json`.
- Extracts `observed_snapshot_counts: dict[str, int]` from `empirical_profile.json` (`snapshot_stats` + `event_stats["Status"]`) and `observed_triggers: dict[tuple[str, str], int]` from `snapshot_triggers`.

### Stage 3 — `resolvers/hydration_resolver.py`
1. Validates every declared snapshot exists in `snapshot_models` (fail-fast on typo or removed model).
2. Validates every `target_slice` and every `clears_slices` entry exists in `rules.state_slices` (fail-fast).
3. Validates every `trigger_events` item and every lifecycle reset event name exists in `all_models` (fail-fast).
4. Sorts snapshots by `(hydration_priority, model_name)` to produce deterministic `cold_start_order`.
5. Overlays empirical counts (`observed_snapshot_count`, `observed_trigger_counts`), computes `unmapped_schema_snapshots` (any `snapshot_model` in `schema_catalog.json` missing from `rules/hydration_rules.toml`), and lists `uncurated_empirical_triggers` (observed `Journal -> Snapshot` pairs not in `trigger_events`).

### Stage 4 — `synthesizer.py` (Strictly Pure — `INV-UNI-03`)
- Imports **only** `ed_hydration_mapper.models` and stdlib (`difflib`, `json`, `pathlib`, `typing`).
- Emits 2 deterministic artifacts:
  1. `data/derived/ed_hydration_mapper/snapshot_hydration_map.json` (RFC 0002 envelope, `sort_keys=True`, propagated `source_evidence.corpus_cache`).
  2. `docs/reference/derived/snapshot_hydration_map.md` (with `DO NOT EDIT BY HAND` banner).

---

## 5. Verification Plan

1. `uv sync --all-extras --all-packages` installs `ed-hydration-map` CLI.
2. `uv run ed-hydration-map build` emits both artifacts offline.
3. `uv run ed-hydration-map check` passes byte-for-byte with zero disk writes.
4. `uv run pytest tools/ed-hydration-mapper/tests/` and `uv run mypy --strict tools/ed-hydration-mapper/src/` pass cleanly.
5. `uv run python scripts/verify.py` passes all 41+ architecture tests + all 5 auto-discovered CLI drift checks (`ed-corpus-mine`, `ed-fidelity-matrix`, `ed-hydration-map`, `ed-mutex-resolve`, `ed-schema-catalog`).
6. All 5 GitHub Actions PR status checks pass on PR #8.
