---
title: "ADR 0007: Pipeline 5 — Companion Snapshot & Lifecycle Reset Map (`tools/ed-hydration-mapper/`)"
status: "Proposed"
tags: ["adr", "architecture", "ed-hydration-mapper", "derivation-pipeline", "layer-2", "rfc-0001", "rfc-0002"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "0003_ed_schema_catalog_pipeline_architecture.md"
    - "0004_ed_corpus_miner_pipeline_architecture.md"
---

# ADR 0007: Pipeline 5 — Companion Snapshot & Lifecycle Reset Map (`tools/ed-hydration-mapper/`)

## 1. Context & Problem Statement

*Elite Dangerous* state cannot be reconstructed from Journal events alone:

1. **Companion JSON Snapshots:** Authoritative bulk state (cargo hold, ship modules, active nav route, station market, outfitting, shipyard, Odyssey backpack & ship locker, and live `Status.json`) is emitted as companion snapshot files (`telemetry.snapshot` / `telemetry.status`) alongside lightweight Journal trigger stubs.
2. **Lifecycle Reset Boundaries:** Certain events (`LoadGame`, `Died`, `Shutdown`, `Resurrect`, `ShipyardSwap`, `Embark`, `Disembark`, `Undocked`, `FSDJump`, `LaunchSRV`, `DockSRV`) invalidate transient state slices (for example, `Undocked` clears station market/outfitting/shipyard caches; `Died` clears active cargo, combat target, and nav route).

Without a validated, version-locked contract mapping companion snapshots to cold-start hydration order, trigger events, and lifecycle reset rules, runtime reducers risk stale state surviving across ship swaps, station undocks, or session restarts.

This ADR establishes **Pipeline 5 (`tools/ed-hydration-mapper/`)**, the final **Layer 2 Resolution Pipeline** — running **100% offline** in both local development and GitHub Actions CI.

---

## 2. RFC 0002 §8 Conformance Declaration

| Checklist Item | Concrete Specification |
| :--- | :--- |
| **1. Workspace Package & CLI** | `tools/ed-hydration-mapper/` -> `[project.scripts]` `ed-hydration-map = "ed_hydration_mapper.cli:main"` (`build [--allow-main]`, `check`, `status`). |
| **2. Valid Input Manifest** | Class 3 (Frozen Layer 1 JSON): `data/derived/ed_schema_catalog/schema_catalog.json` + `data/derived/ed_corpus_miner/empirical_profile.json`.<br>Class 2 (Declarative Rules): `tools/ed-hydration-mapper/rules/hydration_rules.toml`. |
| **3. Stage 1–4 Mapping** | Stage 1 (`gate.py`): Verify root `pyproject.toml` `ed-models` pin == `schema_catalog.json`, fingerprint both Layer 1 JSONs + `rules/hydration_rules.toml`, and carry over `source_evidence.corpus_cache`.<br>Stage 2 (`extractors/hydration_loader.py`): Load all `snapshot_model` and `journal_event` names from `schema_catalog.json`, plus `snapshot_stats` and `snapshot_triggers` from `empirical_profile.json`.<br>Stage 3 (`resolvers/hydration_resolver.py`): Validate every snapshot name, trigger event, and lifecycle reset event declared in `rules/hydration_rules.toml` against `schema_catalog.json`, compute deterministic cold-start hydration order, cross-check empirical `snapshot_triggers`, and surface unmapped companion snapshots or uncurated empirical trigger pairs.<br>Stage 4 (`synthesizer.py`): Strictly pure (`INV-UNI-03`) deterministic emitter for `snapshot_hydration_map.json` and `snapshot_hydration_map.md` + offline `check`. |
| **4. Standard Output Paths** | Tier-2 JSON: `data/derived/ed_hydration_mapper/snapshot_hydration_map.json`.<br>Tier-2 Markdown: `docs/reference/derived/snapshot_hydration_map.md` (with `DO NOT EDIT BY HAND` banner).<br>Tier-3 `_generated/`: *(none)*. |
| **5. Human-Verification Trigger** | PR diff on `snapshot_hydration_map.md` surfaces any unmapped `ed-models` companion snapshots (e.g., added in a future release) and any empirical `Journal -> Snapshot` trigger pairs observed in gameplay that are not yet curated in `rules/hydration_rules.toml`. |
| **6. CI Gate Command** | `uv run ed-hydration-map check` (100% offline byte-for-byte verification; auto-discovered by `scripts/verify.py` and CI). |

---

## 3. Architectural Decisions

### 3.1 Strict Schema Validation of Snapshots, Triggers, and Lifecycle Events
- Every `[snapshots.<name>]` entry must correspond to a real `snapshot_model` in `schema_catalog.json` (or an explicitly declared alias such as `NavRouteClear` sharing the `NavRoute` snapshot channel).
- Every `trigger_events` entry and every `[lifecycle_resets.<EventName>]` key must exist as a valid model in `schema_catalog.json` — preventing silent typos in reset rules.
- Every `clears_slices` reference must reference a declared state slice in `[state_slices]`, guaranteeing referential integrity across the entire hydration & reset map.

### 3.2 Deterministic Cold-Start Hydration Order
Each companion snapshot declares a numeric `hydration_priority` (lower runs first) so runtime cold-start hydration applies foundational state (`Status` -> `Cargo`/`ModuleInfo`/`NavRoute` -> `ShipLocker`/`Backpack` -> station `Market`/`Outfitting`/`Shipyard`/`FCMaterials`) in a single deterministic sequence.

### 3.3 Empirical Trigger Cross-Check (HITL Advisory)
Stage 3 overlays `empirical_profile.json` `snapshot_triggers` onto each curated snapshot entry:
- Curated triggers observed in real gameplay are tagged with their empirical `observed_trigger_count`.
- Observed empirical `Journal -> Snapshot` pairs not yet listed in `trigger_events` (such as incidental `Music -> ShipLocker` transitions) are surfaced in `uncurated_empirical_triggers` for human review without auto-mutating `rules/hydration_rules.toml`.

---

## 4. Consequences

### Positive
- Completes the entire 5-pipeline deterministic derivation ecosystem specified in RFC 0001.
- Gives runtime `ed-state-client` hydrators and reducers an audited, version-locked blueprint for cold-start loading and transient state clearing.

### Trade-Offs
- Lifecycle reset semantics (`clears_slices`) are domain-curated in `rules/hydration_rules.toml` because Journal streams do not explicitly emit "clear slice X" opcodes; schema validation guarantees every referenced event and slice stays valid across `ed-models` upgrades.

---

## 5. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [ADR 0003: Pipeline 1 — `ed-schema-catalog`](0003_ed_schema_catalog_pipeline_architecture.md)
- [ADR 0004: Pipeline 2 — `ed-corpus-miner`](0004_ed_corpus_miner_pipeline_architecture.md)
- [SDD 0006: `ed-hydration-mapper` Pipeline Implementation Design](../designs/0006_ed_hydration_mapper_pipeline_sdd.md)
