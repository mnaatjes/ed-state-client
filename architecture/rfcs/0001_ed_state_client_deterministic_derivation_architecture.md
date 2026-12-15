---
title: "RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem"
tags: ["rfc", "architecture", "ed-state-client", "derivation-pipeline", "rfc-0002", "schema-driven-development"]
created_at: "2026-12-14"
last_updated_at: "2026-12-15"
---

# RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem

## 1. Executive Summary

`ed-state-client` transforms a live stream of *Elite Dangerous* events (`ed-event-client` / `ed-models`) into a reliable, queryable **State Projection** (commander, ship, location, flight mode, inventory, and status flags).

Building trustworthy state reducers requires **five distinct derived datasets** — static event schemas, anonymized empirical gameplay statistics, ranked property-to-event fidelity maps, validated mutual-exclusivity (mutex) rules, and companion-snapshot hydration/reset maps.

Rather than collapsing all five concerns into one monolithic script, this RFC instantiates the canonical **Multi-Pipeline `tools/*` Workspace Blueprint** defined in [RFC 0002](0002_canonical_deterministic_derivation_pipeline_blueprint.md). `ed-state-client` composes **five small, isolated, RFC 0002-compliant derivation pipelines** under `tools/`, communicating **only** through frozen, version-stamped Tier-2 JSON artifacts in `data/derived/`.

---

## 2. Ecosystem Overview: The Five Pipelines

```mermaid
flowchart TD
    subgraph SOURCES["Primary Sources & Staging (RFC 0003)"]
        UP["Pinned ed-models (vX.Y.Z)\n(pyproject.toml)"]
        SYNC["tools/ed-data-sync/\n(uv run ed-data-sync pull)\n-> .local/data/manifest.json + snapshots/"]
    end

    subgraph TIER1["Layer 1: Foundation Pipelines (Independent)"]
        P1["1. ed-schema-catalog\n(uv run ed-schema-catalog build | check)"]
        P2["2. ed-corpus-miner\n(uv run ed-corpus-mine build | check)"]
    end

    subgraph FROZEN1["Tier-2 Frozen Foundation JSON"]
        F1["data/derived/ed_schema_catalog/\nschema_catalog.json"]
        F2["data/derived/ed_corpus_miner/\nempirical_profile.json"]
    end

    subgraph TIER2["Layer 2: Resolution Pipelines (100% Offline in CI)"]
        P3["3. ed-fidelity-matrix\n(uv run ed-fidelity-matrix build | check)"]
        P4["4. ed-mutex-resolver\n(uv run ed-mutex-resolve build | check)"]
        P5["5. ed-hydration-mapper\n(uv run ed-hydration-map build | check)"]
    end

    subgraph FROZEN2["Tier-2 Derived Contracts & Optional _generated/"]
        O3["property_event_matrix.json\n+ canonical_property_map.md"]
        O4["mutex_matrix.json\n+ mutex_review.md (HITL)\n+ _generated/mutex_groups.py"]
        O5["snapshot_hydration_map.json\n+ snapshot_hydration_map.md"]
    end

    subgraph RUNTIME["Runtime Package & CI Gates"]
        RT["src/ed_state_client/core/\n(Hand-Written Reducers & State Engine)"]
        CI["tests/architecture/\n(5x CLI check + Invariant Tests)"]
    end

    UP --> P1 --> F1
    SYNC -.->|"Registered Snapshot (Read-Only)"| P2 --> F2

    F1 --> P3
    F2 --> P3
    F1 --> P4
    F2 --> P4
    F1 --> P5
    F2 --> P5

    P3 --> O3
    P4 --> O4
    P5 --> O5

    O4 -.-> RT
    O3 -.-> CI
    O4 -.-> CI
    O5 -.-> CI
    RT --> CI
```

### 2.1 Master Pipeline & Dataset Inventory

| # | Pipeline Package (`tools/*`) | Formal CLI | Primary Inputs | JSON Output Path | Docs / Generated Output Path | Why `ed-state-client` Needs It |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `tools/ed-schema-catalog/` | `ed-schema-catalog` | Pinned `ed-models` (AST/types) | `data/derived/ed_schema_catalog/schema_catalog.json` | `docs/reference/derived/ed_schema_catalog.md` | Single authoritative inventory of every event, field, type, bitmask enum (`StatusFlags`/`StatusFlags2`), inheritance link, and nullability (`T` vs. `T \| None`). |
| 2 | `tools/ed-corpus-miner/` | `ed-corpus-mine` | Registered `corpus_cache` snapshot from `.local/data/manifest.json` (staged by `ed-data-sync`) | `data/derived/ed_corpus_miner/empirical_profile.json` | `docs/reference/derived/ed_corpus_miner_summary.md` | Anonymized statistical summary (event cadence, transition sequences, flag co-occurrence counts, field presence rates) with zero raw payloads or personal data. |
| 3 | `tools/ed-fidelity-matrix/` | `ed-fidelity-matrix` | `schema_catalog.json` + `empirical_profile.json` + `rules/overrides.toml` | `data/derived/ed_fidelity_matrix/property_event_matrix.json` | `docs/reference/derived/canonical_property_map.md`<br>`docs/reference/derived/ed_fidelity_matrix_review.md` | Ranks **primary** vs. **fallback** writer events per state property and flags `*unmapped*` fields so reducers never collide or silently drift. |
| 4 | `tools/ed-mutex-resolver/` | `ed-mutex-resolve` | `schema_catalog.json` + `empirical_profile.json` + `rules/mutex_specs.toml` | `data/derived/ed_mutex_resolver/mutex_matrix.json` | `docs/reference/derived/ed_mutex_resolver_review.md`<br>`src/ed_state_client/_generated/mutex_groups.py` *(optional)* | Validates mutually exclusive state groups (`IN_MAIN_SHIP`/`IN_SRV`/`ON_FOOT`; `DOCKED`/`SUPERCRUISE`) and surfaces empirical contradictions to human review. |
| 5 | `tools/ed-hydration-mapper/` | `ed-hydration-map` | `schema_catalog.json` + `empirical_profile.json` + `rules/hydration_rules.toml` | `data/derived/ed_hydration_mapper/snapshot_hydration_map.json` | `docs/reference/derived/snapshot_hydration_map.md` | Maps companion JSON files (`Status.json`, `Cargo.json`, `NavRoute.json`, etc.) to trigger events and lifecycle reset boundaries (`LoadGame`, `Died`, `Shutdown`). |

---

## 3. Detailed Specification of Each Pipeline (RFC 0002 Conformance)

Every pipeline below strictly implements [RFC 0002](0002_canonical_deterministic_derivation_pipeline_blueprint.md)'s 5-stage contract (`Stage 0 CLI -> Stage 1 Gate -> Stage 2 Extraction -> Stage 3 Resolution -> Stage 4 Deterministic Synthesis`), emits the RFC 0002 canonical JSON provenance envelope, and writes Markdown summaries to `docs/reference/derived/`. None of the pipelines pull external data directly; external empirical acquisition is owned exclusively by `tools/ed-data-sync/` ([RFC 0003](0003_staging_snapshot_acquisition_and_manifest_controller.md)).

### 3.1 Pipeline 1: `ed-schema-catalog` (Static Schema & Structural Analysis)

- **Package & CLI:** `tools/ed-schema-catalog/` -> `uv run ed-schema-catalog build | check | status`
- **Valid Inputs:** Pinned `ed-models` installed in `.venv` (Class 1).
- **Stage 1–4 Processes:**
  - *Stage 1 (Gate):* Verify root `pyproject.toml` `ed-models` pin == installed `.venv` version.
  - *Stage 2 (Extraction):* Pure AST & dataclass reflection over `ed-models` to extract classes, fields, types, **optionality/nullability** (`T` vs. `T | None`), **inheritance & module grouping**, **shared-field candidate writer graphs**, and all **`StatusFlags` (32 bits) / `StatusFlags2` (20 bits)** enum definitions.
  - *Stage 3 (Resolution):* Normalize type representations and verify zero unparseable annotations or missing base classes.
  - *Stage 4 (Synthesis):* Emit sorted `data/derived/ed_schema_catalog/schema_catalog.json` and `docs/reference/derived/ed_schema_catalog.md`.
- **HITL Trigger:** Fails or flags if an upstream `ed-models` release introduces unrecognized base types or breaking field removals.

### 3.2 Pipeline 2: `ed-corpus-miner` (Empirical Gameplay Profiler)

- **Package & CLI:** `tools/ed-corpus-miner/` -> `uv run ed-corpus-mine build [--snapshot <id>] | check | status`
- **Valid Inputs:** Registered immutable `corpus_cache` snapshot from `.local/data/manifest.json` (staged by `ed-data-sync`, Class 4; opened read-only `file:<path>?mode=ro`) + optional `rules/miner_config.toml` (Class 2). **Never** pulls directly from external repos or raw host journal files.
- **Stage 1–4 Processes:**
  - *Stage 1 (Gate):* Resolve target `snapshot_id` (default: active `corpus_cache` in `.local/data/manifest.json`), verify its `sha256` digest matches the manifest, and verify `producer_version` provenance tags.
  - *Stage 2 (Extraction):* Query raw `payload_json` (unhydrated ground truth), event names, timestamps, and raw `Status.json` `Flags`/`Flags2` bitmasks while filtering out control-plane topics (`telemetry.audit`, `telemetry.file_delta`) and exporting zero raw payloads or commander identifiers.
  - *Stage 3 (Resolution):* Compute event frequency/cadence ($\lambda$), median inter-arrival times ($\Delta t$), adjacent event chronology transition counts (e.g., `StartJump -> FSDJump`), `StatusFlags` pairwise co-occurrence matrix, and non-null field presence rates.
  - *Stage 4 (Synthesis):* Emit compact (~50–200 KB), anonymized `data/derived/ed_corpus_miner/empirical_profile.json` (stamping `snapshot_id` + `sha256` into `input_fingerprints`) and `docs/reference/derived/ed_corpus_miner_summary.md`.
- **CI Rule:** `ed-corpus-mine build` runs **periodically and locally** after `uv run ed-data-sync pull --source corpus_cache`. In CI, `ed-corpus-mine check` validates the committed `empirical_profile.json` envelope/schema without requiring `.local/data/`.

### 3.3 Pipeline 3: `ed-fidelity-matrix` (Property-to-Event Ranking)

- **Package & CLI:** `tools/ed-fidelity-matrix/` -> `uv run ed-fidelity-matrix build | check | status`
- **Valid Inputs:** `schema_catalog.json` + `empirical_profile.json` (Class 3) + curated `tools/ed-fidelity-matrix/rules/overrides.toml` (Class 2).
- **Stage 1–4 Processes:**
  - *Stage 1 (Gate):* Verify `schema_catalog.json` matches pinned `ed-models` version and fingerprint `empirical_profile.json` + `overrides.toml`.
  - *Stage 2 (Extraction):* Load candidate writer graphs and nullability from `schema_catalog.json`, plus cadence and field-presence rates from `empirical_profile.json`.
  - *Stage 3 (Resolution):* **Score and rank** candidate writer events per state property into **primary** vs. **fallback** sources (combining nullability, empirical cadence, field presence, and explicit overrides); flag `*unmapped*` properties.
  - *Stage 4 (Synthesis):* Emit `data/derived/ed_fidelity_matrix/property_event_matrix.json` and `docs/reference/derived/canonical_property_map.md`.
- **HITL Trigger:** Surfaces newly discovered properties or ranking shifts between releases in `docs/reference/derived/ed_fidelity_matrix_review.md` for PR review.

### 3.4 Pipeline 4: `ed-mutex-resolver` (Mutual-Exclusivity & Clearing Invariants)

- **Package & CLI:** `tools/ed-mutex-resolver/` -> `uv run ed-mutex-resolve build | check | status`
- **Valid Inputs:** `schema_catalog.json` + `empirical_profile.json` (Class 3) + curated `tools/ed-mutex-resolver/rules/mutex_specs.toml` (Class 2).
- **Stage 1–4 Processes:**
  - *Stage 1 (Gate):* Verify upstream artifact versions and parse `rules/mutex_specs.toml`.
  - *Stage 2 (Extraction):* Load `StatusFlags` / `StatusFlags2` bitmasks from `schema_catalog.json` and observed pairwise co-occurrence counts from `empirical_profile.json`.
  - *Stage 3 (Resolution):* Validate every declared mutex group against `ed-models` flag names, cross-check against empirical co-occurrence (flagging any **contradiction** where two supposedly mutually exclusive flags appeared together in real gameplay), and list zero-co-occurrence pairs as **candidate** mutexes.
  - *Stage 4 (Synthesis):* Emit `data/derived/ed_mutex_resolver/mutex_matrix.json`, `docs/reference/derived/ed_mutex_resolver_review.md`, and (optionally) `src/ed_state_client/_generated/mutex_groups.py`.
- **HITL Trigger:** Never auto-edits `rules/mutex_specs.toml`. Contradictions fail the gate immediately; new candidate mutexes are listed in the review report for deliberate human curation.

### 3.5 Pipeline 5: `ed-hydration-mapper` (Companion Snapshot & Lifecycle Reset Map)

- **Package & CLI:** `tools/ed-hydration-mapper/` -> `uv run ed-hydration-map build | check | status`
- **Valid Inputs:** `schema_catalog.json` + `empirical_profile.json` (Class 3) + curated `tools/ed-hydration-mapper/rules/hydration_rules.toml` (Class 2).
- **Stage 1–4 Processes:**
  - *Stage 1 (Gate):* Verify upstream artifact versions and parse `rules/hydration_rules.toml`.
  - *Stage 2 (Extraction):* Load companion snapshot models (`Status`, `Cargo`, `Market`, `ModulesInfo`, `NavRoute`, `Outfitting`, `Shipyard`, `ShipLocker`, `Backpack`) and lifecycle events (`LoadGame`, `Died`, `Shutdown`, `Resurrect`, `ShipyardSwap`, `Embark`, `Disembark`) from `schema_catalog.json`, plus empirical transition sequences from `empirical_profile.json`.
  - *Stage 3 (Resolution):* Map each companion snapshot file to its journal trigger events, target state slice, and cold-start hydration order; bind lifecycle reset boundaries to the exact transient state slices they must clear.
  - *Stage 4 (Synthesis):* Emit `data/derived/ed_hydration_mapper/snapshot_hydration_map.json` and `docs/reference/derived/snapshot_hydration_map.md`.
- **HITL Trigger:** Surfaces unmapped companion snapshots or observed journal-to-snapshot pairs missing from `hydration_rules.toml`.

---

## 4. Directory Topology & Exact Output Routing Inside `ed-state-client`

Directly instantiating [RFC 0002 Section 5.1](0002_canonical_deterministic_derivation_pipeline_blueprint.md#51-single-pipeline-vs-multi-pipeline-option) and [RFC 0003](0003_staging_snapshot_acquisition_and_manifest_controller.md):

```text
ed-state-client/
├── pyproject.toml                       # Pins ed-models; [tool.uv.workspace] members = ["tools/*"]
├── src/
│   └── ed_state_client/                 # Shipped runtime wheel (ZERO imports from tools/*)
│       ├── _generated/                  # Optional read-only runtime lookup modules (never hand-edited)
│       │   └── mutex_groups.py          # Emitted by Pipeline 4 (ed-mutex-resolver)
│       └── core/                        # Hand-written state models, pure reducers, state engine
├── tools/                               # Dev-only workspace packages (never published)
│   ├── ed-data-sync/                    # Staging Controller (RFC 0003) -> CLI: `ed-data-sync`
│   ├── ed-schema-catalog/               # Pipeline 1 -> CLI: `ed-schema-catalog`
│   ├── ed-corpus-miner/                 # Pipeline 2 -> CLI: `ed-corpus-mine`
│   ├── ed-fidelity-matrix/              # Pipeline 3 -> CLI: `ed-fidelity-matrix`
│   ├── ed-mutex-resolver/               # Pipeline 4 -> CLI: `ed-mutex-resolve`
│   └── ed-hydration-mapper/             # Pipeline 5 -> CLI: `ed-hydration-map`
├── data/
│   └── derived/                         # Common Tier-2 canonical JSON root (committed, read-only, excluded from wheel)
│       ├── ed_schema_catalog/
│       │   └── schema_catalog.json
│       ├── ed_corpus_miner/
│       │   └── empirical_profile.json
│       ├── ed_fidelity_matrix/
│       │   └── property_event_matrix.json
│       ├── ed_mutex_resolver/
│       │   └── mutex_matrix.json
│       └── ed_hydration_mapper/
│           └── snapshot_hydration_map.json
├── docs/
│   └── reference/
│       └── derived/                     # Common Tier-2 Markdown output root (committed, read-only)
│           ├── ed_schema_catalog.md
│           ├── ed_corpus_miner_summary.md
│           ├── canonical_property_map.md
│           ├── ed_fidelity_matrix_review.md
│           ├── ed_mutex_resolver_review.md
│           └── snapshot_hydration_map.md
├── tests/
│   ├── fixtures/                        # Tiny deterministic JSON fixtures for offline unit tests
│   └── architecture/                    # Runs all 5 CLI `check` gates + reducer invariant tests
└── .local/                              # Gitignored! Common Tier-1 staging store (managed by ed-data-sync)
    └── data/
        ├── manifest.json                # Provenance index of all local snapshots
        ├── snapshots/<source>/          # Immutable read-only snapshots (`chmod 444`)
        └── cache/                       # Disposable per-pipeline scratch caches
```

### 4.1 Per-Pipeline Output Routing Table (Canonical Paths)

Every tool under `tools/*` writes **only** to its explicitly assigned output paths below — never into another pipeline's directory or into hand-written `src/ed_state_client/core/`:

| Tool / Pipeline | Tier-1 Local Output (`.local/data/` — Gitignored) | Tier-2 Machine-Readable JSON (`data/derived/`) | Tier-2 Human-Readable Markdown (`docs/reference/derived/`) | Tier-3 Runtime Lookup (`src/ed_state_client/_generated/`) |
| :--- | :--- | :--- | :--- | :--- |
| **`ed-data-sync`** *(Staging)* | `.local/data/manifest.json` + `.local/data/snapshots/<source>/*` | *(none)* | *(none)* | *(none)* |
| **1. `ed-schema-catalog`** | *(none)* | `data/derived/ed_schema_catalog/schema_catalog.json` | `docs/reference/derived/ed_schema_catalog.md` | *(none)* |
| **2. `ed-corpus-miner`** | *(optional disposable cache: `.local/data/cache/ed_corpus_miner.db`)* | `data/derived/ed_corpus_miner/empirical_profile.json` | `docs/reference/derived/ed_corpus_miner_summary.md` | *(none)* |
| **3. `ed-fidelity-matrix`** | *(none)* | `data/derived/ed_fidelity_matrix/property_event_matrix.json` | `docs/reference/derived/canonical_property_map.md` + `docs/reference/derived/ed_fidelity_matrix_review.md` | *(none)* |
| **4. `ed-mutex-resolver`** | *(none)* | `data/derived/ed_mutex_resolver/mutex_matrix.json` | `docs/reference/derived/ed_mutex_resolver_review.md` | `src/ed_state_client/_generated/mutex_groups.py` *(optional — see Section 6)* |
| **5. `ed-hydration-mapper`** | *(none)* | `data/derived/ed_hydration_mapper/snapshot_hydration_map.json` | `docs/reference/derived/snapshot_hydration_map.md` | *(none)* |

---

## 5. Execution Order & CI Verification

### 5.1 Local Regeneration Workflow (Non-`main` Branch Only)

1. **Stage External Snapshot & Refresh Empirical Profile (only when new gameplay data is harvested):**
   ```bash
   uv run ed-data-sync pull --source corpus_cache
   uv run ed-corpus-mine build
   ```
2. **Schema & Downstream Derivation (whenever `ed-models`, `empirical_profile.json`, or `rules/*.toml` changes):**
   ```bash
   uv run ed-schema-catalog build
   uv run ed-fidelity-matrix build
   uv run ed-mutex-resolve build
   uv run ed-hydration-map build
   ```
3. **Human Review (HITL):** Inspect `git diff` and `docs/reference/derived/*_review.md`, deliberately update `rules/*.toml` or reducers if needed, re-run `build`, and open a PR.

### 5.2 Offline CI Drift & Invariant Gate (Every PR & `main`)

CI never runs `ed-data-sync pull`, never requires `.local/data/`, and never auto-commits. It runs all five read-only verification gates plus standard quality checks:

```bash
uv run ed-schema-catalog check
uv run ed-corpus-mine check
uv run ed-fidelity-matrix check
uv run ed-mutex-resolve check
uv run ed-hydration-map check
uv run pytest tests/architecture/
```

---

## 6. Open Decisions for Next Phase (ADR / SDD)

1. **Runtime `_generated/` vs. Test-Only Enforcement for Pipeline 4:** Confirm whether `ed-mutex-resolver` emits `src/ed_state_client/_generated/mutex_groups.py` for direct runtime enforcement, or keeps `mutex_matrix.json` strictly in `data/derived/` validated by `tests/architecture/`.
2. **Bootstrap Order:** Implement `ed-data-sync` (RFC 0003) + Layer 1 (`ed-schema-catalog`, `ed-corpus-miner`) first to establish the two frozen foundation JSON artifacts before building Layer 2 (`ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`) and `src/ed_state_client/core/`.

---

## 7. Related Documents

- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)](0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [RFC 0003: Staging & Snapshot Acquisition Controller (`ed-data-sync`)](0003_staging_snapshot_acquisition_and_manifest_controller.md)
- [Note 0014: Schema-Driven Development](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0014_schema_driven_development_invariants.md)
- [Note 0015: Build-Time Derivation Pipelines](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0015_build_time_derivation_pipelines_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/reference/derivation_architecture_glossary.md)
- [`ed-integration-smoke` RFC 0002: Domain-Aware Predictive Lifecycle & Mutex Resilience](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/rfcs/0002_domain_aware_predictive_lifecycle_and_mutex_resilience.md)
- [`ed-integration-smoke` RFC 0003: Declarative Test-Session Harness (`ed_smoke_harness`)](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/rfcs/0003_declarative_test_session_runner_and_telemetry_diagnostics.md)
