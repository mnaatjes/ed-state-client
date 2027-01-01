---
title: "RFC 0008: ed-harness Corpus Bundle & Derivation Data-Shape Migration"
tags: ["architecture", "rfc", "sdd", "ed-harness", "ed-state-client", "data-shapes"]
created_at: "2027-01-01"
last_updated_at: "2027-01-01"
---

# RFC 0008: `ed-harness` Corpus Bundle & Derivation Data-Shape Migration

- **Status:** Proposed
- **Scope:** `ed-state-client` (`tools/ed-data-sync/`, `tools/ed-corpus-miner/`, `tools/ed-coverage-auditor/`, `tools/ed-schema-catalog/`, `pyproject.toml`)
- **Supersedes / Updates:** Legacy `ed-smoke-harness` SQLite input assumptions in `RFC 0001`, `RFC 0003`, and `RFC 0006`

---

## 1. Context & Problem Statement

`ed-state-client` relies on an 8-tool Pattern B Multi-Stage Derivation Pipeline. Downstream resolution and compilation tools (`ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`, and `ed-reducer-compiler`) are already decoupled from raw capture formats because they consume committed Stage 1/2 JSON Intermediate Representations (`data/derived/ed_schema_catalog/schema_catalog.json` and `data/derived/ed_corpus_miner/empirical_profile.json`).

However, the **inbound acquisition and profiling stages** still assume legacy `ed-smoke-harness` SQLite schemas that have been replaced by `ed-harness`:

1. **`tools/ed-data-sync/sources.toml`:** Configures `sqlite_backup` pointing to `../ed-integration-smoke/.local/db/corpus_cache.db` (`raw_telemetry_events`) and `diagnostics.db` (`audit_sessions`, `hydrated_observations`).
2. **`tools/ed-corpus-miner/src/ed_corpus_miner/extractors/corpus_reader.py`:** Hardcodes `sqlite3` `SELECT rowid, topic, timestamp, payload_json FROM raw_telemetry_events`, and cannot ingest `ed-harness` `.jsonl`, `.jsonl.gz`, or portable `corpus_bundle_<YYYYMMDD>/` directories.
3. **`tools/ed-coverage-auditor/src/ed_coverage_auditor/gate.py`:** Queries a legacy `reducer_variances` table in `diagnostics.db`.
4. **`pyproject.toml` / `ed-schema-catalog`:** Pins `ed-models` at `v0.2.3`, whereas `ed-models` `v0.3.0` now provides Spec-Driven `_generated/{events,catalogs}/` modules.

---

## 2. Target Data-Shape Architecture

### 2.1 `ed-harness` Portable Corpus Bundle Input (`Stage 0` & `Stage 2`)

`ed-harness` (`BundleExportPort` / `export_bundle.py`) produces deterministic, redacted, self-describing bundles under `.local/exports/corpus_bundle_<YYYYMMDD>/`:

```text
corpus_bundle_<YYYYMMDD>/
  manifest.json                  # ed_harness_version, total_input_envelopes, SHA-256 checksums
  facsimiles/
    <topic>.jsonl(.gz)           # Deduplicated HarnessEnvelope JSON lines
  <calculator_artifact>.json     # Pluggable calculator summaries
```

Each line in `facsimiles/<topic>.jsonl(.gz)` uses the `HarnessEnvelope` shape:

```json
{
  "category": "journal",
  "topic": "ed.journal.raw",
  "timestamp_ns": 1735689600000000000,
  "source": "journal_watcher",
  "payload": {
    "event": "FSDJump",
    "StarSystem": "Sol"
  }
}
```

#### Required Changes

1. **`tools/ed-data-sync/`:**
   - Add a `corpus_bundle` adapter (and `jsonl_replay` adapter) alongside `sqlite_backup`.
   - Validate `ed-harness` `manifest.json` SHA-256 checksums on `pull` and `verify`, recording `ed_harness_version` in `.local/data/manifest.json`.
   - Update `sources.toml` to register `ed_harness_bundle` (`format = "corpus_bundle"`) as the primary corpus source while retaining `sqlite_backup` as a legacy/optional adapter.
2. **`tools/ed-corpus-miner/` (`corpus_reader.py`):**
   - Dispatch by staged snapshot `format` (`corpus_bundle`, `jsonl`, or `sqlite`).
   - Implement `HarnessBundleReader` / `JsonlEnvelopeReader` reading `facsimiles/*.jsonl(.gz)` and normalizing `timestamp_ns` (nanosecond int -> ISO-8601 UTC / monotonic ordering) and `payload` (dict) into the **existing** `ExtractedCorpus` -> `empirical_profile.json` IR contract.
   - Preserve `empirical_profile.json` output schema and `input_fingerprints` (`ENF-SDD-06`) so `ed-fidelity-matrix`, `ed-mutex-resolver`, and `ed-hydration-mapper` require **zero** downstream schema changes.

---

### 2.2 `ed-coverage-auditor` Diagnostics Alignment (`Stage 4`)

`ed-coverage-auditor` must stop relying on legacy `ed-smoke-harness` `diagnostics.db` (`reducer_variances`). Two supported paths:

1. **Preferred (`ed-harness` Calculator Artifact):** Register a `coverage_variance` calculator in `ed-harness` `BundleExportPort` so `corpus_bundle_<YYYYMMDD>/` emits `reducer_variances.json` directly inside the bundle.
2. **Fallback (`ed-integration-smoke` Session Diagnostics):** Read standardized session variance JSON emitted by `ed-integration-smoke` into `.local/data/`.

In both cases, `ed-coverage-auditor` continues emitting `data/derived/ed_coverage_auditor/coverage_opportunities.json` and `docs/reference/derived/coverage_opportunities.md`.

---

### 2.3 `ed-models` `v0.3.0` Alignment (`Stage 1` & `Stage 5`)

1. Bump `ed-models` pin in `ed-state-client/pyproject.toml` from `v0.2.3` to `v0.3.0` and re-lock `uv.lock`.
2. Verify `ed-schema-catalog` inspects both `ed_models.core.domain` and `ed_models._generated.events` (re-exported via `ed_models.core.domain.events`).
3. Re-run the full derivation chain (`ed-schema-catalog build` -> `ed-fidelity-matrix build` -> `ed-mutex-resolve build` -> `ed-hydration-map build` -> `ed-reducer-compile build`) and verify `scripts/verify.py`.

---

## 3. Non-Goals & Deferred Execution

- **No immediate code edits** are included in this RFC; implementation will occur on a dedicated feature branch when `ed-state-client` is upgraded to `ed-models` `v0.3.0` and `ed-harness` bundle exports.
- **Stage 3 (`ed-mutex-resolver`, `ed-fidelity-matrix`, `ed-hydration-mapper`) and Stage 5 (`ed-reducer-compiler`) JSON IR schemas remain unchanged**, preserving existing HitL overrides and reducer YAML specs.
