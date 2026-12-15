---
title: "SDD 0003: Pipeline 2 — `tools/ed-corpus-miner/` Implementation Design"
tags: ["sdd", "architecture", "ed-corpus-miner", "empirical", "sqlite", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0004_ed_corpus_miner_pipeline_architecture.md"
---

# SDD 0003: Pipeline 2 — `tools/ed-corpus-miner/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the exact package layout, immutable IR models, Stage 1–4 modules, anonymized `empirical_profile.json` schema, offline CI `check` behavior, and automated test suite for **Pipeline 2 (`tools/ed-corpus-miner/`)**.

---

## 2. Package Layout (`tools/ed-corpus-miner/`)

```text
tools/ed-corpus-miner/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-corpus-mine` CLI
├── rules/
│   └── miner_config.toml                # Declarative filter config (excluded topics, trigger window)
├── src/
│   └── ed_corpus_miner/
│       ├── __init__.py
│       ├── models.py                    # Immutable IRs: SnapshotEvidence, MinerConfig, ValidatedInputManifest, RawEventSample, EventStat, ResolvedProfile
│       ├── gate.py                      # Stage 1: Resolve snapshot in .local/data/manifest.json, verify sha256, strip local fields, hash miner_config.toml
│       ├── extractors/
│       │   ├── __init__.py
│       │   └── corpus_reader.py         # Stage 2: Pure read-only SQLite scan (file:<path>?mode=ro) over raw_telemetry_events
│       ├── resolvers/
│       │   ├── __init__.py
│       │   └── profile_resolver.py      # Stage 3: Cadence, median dt, field presence, transitions, snapshot triggers, StatusFlags co-occurrence
│       ├── synthesizer.py               # Stage 4: Strictly pure JSON + Markdown emitter & dual-mode offline/local check
│       └── cli.py                       # Stage 0: `uv run ed-corpus-mine build [--snapshot <id>] [--allow-main] | check | status`
└── tests/
    ├── test_gate.py                     # Manifest resolution, sha256 verification, local-field stripping
    ├── test_reader_and_resolver.py      # Cadence, field presence, transitions, snapshot triggers, bitmask co-occurrence
    └── test_synthesizer_and_cli.py      # Determinism, offline CI check mode, drift detection, non-main build guard
```

---

## 3. Declarative Config (`rules/miner_config.toml`)

```toml
[filter]
source_name = "corpus_cache"
excluded_topics = ["telemetry.audit", "telemetry.file_delta"]
snapshot_trigger_window_sec = 5.0
```

---

## 4. Stage-by-Stage Specification

### Stage 1 — `gate.py`
1. Reads `tools/ed-corpus-miner/rules/miner_config.toml` and computes its `sha256` for `input_fingerprints`.
2. Loads `.local/data/manifest.json`, resolves `--snapshot <id>` (or `manifest["active"]["corpus_cache"]`).
3. Verifies the snapshot file exists on disk and its streaming `sha256` matches `manifest.json`.
4. Constructs `SnapshotEvidence` containing **strictly** the 9 propagated RFC 0003 §4.1 fields (`snapshot_id`, `source`, `adapter`, `format`, `sha256`, `row_count`, `producer_versions`, `min_timestamp_utc`, `max_timestamp_utc`) — never carrying over `origin_uri`, `pulled_at_utc`, `relative_path`, `size_bytes`, or `etag`.

### Stage 2 — `extractors/corpus_reader.py`
- Opens the verified snapshot strictly read-only (`sqlite3.connect(f"file:{path}?mode=ro", uri=True)`).
- Queries `SELECT rowid, topic, timestamp, payload_json FROM raw_telemetry_events ORDER BY timestamp ASC, rowid ASC`.
- Counts & skips rows whose `topic` is in `excluded_topics` or whose `payload_json` fails JSON object parsing.
- For each retained row, extracts only lightweight anonymized metadata (`RawEventSample`): `topic`, `event_name` (`payload.get("event")` or `"Status"` for `telemetry.status`), `timestamp_sec` (parsed UTC epoch float), `present_fields: tuple[str, ...]` (keys with non-`None` values), `flags_int: int | None` (`payload.get("Flags")`), `flags2_int: int | None` (`payload.get("Flags2")`).
- **Zero raw payloads or personal strings leave Stage 2.**

### Stage 3 — `resolvers/profile_resolver.py`
Computes deterministic aggregate statistics:
1. **`event_stats`:** Per `event_name` (`journal` + `snapshot` + `Status`): `count`, `cadence_per_hour` (rounded 6 decimals), `median_interval_sec` (rounded 3 decimals, `null` if `< 2` occurrences), `field_presence_rates` (`{field: round(non_null_count / count, 6)}`).
2. **`transition_pairs`:** Adjacent `telemetry.journal` event pairs (`"A -> B": count`), sorted canonically.
3. **`snapshot_triggers`:** For each `telemetry.snapshot` sample, looks back at the most recent `telemetry.journal` sample within `snapshot_trigger_window_sec` (5.0s) and increments `"<JournalEvent> -> <SnapshotEvent>"`.
4. **`status_flags_cooccurrence` & `status_flags2_cooccurrence`:** Across all `telemetry.status` frames:
   - `bit_counts`: `{str(bit): count}` for every bit observed (`0..31` / `0..19`).
   - `pair_counts`: `{"<i>:<j>": count}` (`i < j`) for every pair of bits observed simultaneously (`count > 0`).
5. **`summary`:** `total_rows_scanned`, `mined_rows`, `journal_rows`, `status_rows`, `snapshot_rows`, `excluded_control_rows`, `malformed_rows`, `distinct_events`, `distinct_transitions`, `observation_span_hours`.

### Stage 4 — `synthesizer.py` (Strictly Pure — `INV-UNI-03`)
- Imports **only** `ed_corpus_miner.models` and stdlib (`difflib`, `json`, `pathlib`).
- Renders `data/derived/ed_corpus_miner/empirical_profile.json` (RFC 0002 envelope with `source_evidence.corpus_cache` populated and `sort_keys=True`).
- Renders `docs/reference/derived/ed_corpus_miner_summary.md` (with `<!-- GENERATED BY uv run ed-corpus-mine build — DO NOT EDIT BY HAND -->`).
- Provides `check_offline_artifacts(repo_root)` (for CI without `.local/data/`) and `check_full_artifacts(repo_root, resolved)` (when the exact snapshot is present locally).

---

## 5. Verification Plan

1. `uv sync --all-extras --all-packages` installs `ed-corpus-mine` CLI.
2. `uv run ed-corpus-mine build` mines the active 3,271-row `corpus_cache` snapshot and emits `data/derived/ed_corpus_miner/empirical_profile.json` + `docs/reference/derived/ed_corpus_miner_summary.md`.
3. `uv run ed-corpus-mine check` passes both locally (with `.local/data/`) and offline (verified in unit tests with `.local/data/` absent).
4. `uv run pytest tools/ed-corpus-miner/tests/` passes all Stage 1–4 & CLI tests.
5. `uv run python scripts/verify.py` passes all 41+ architecture tests (`INV-DET-01..05`, `INV-UNI-03/04/06`, `INV-TOP-01..03`, `INV-STG-05`, `INV-BND-01..03`) + both auto-discovered CLI drift gates (`ed-schema-catalog check` and `ed-corpus-mine check`).
6. All 4 independent GitHub Actions PR status checks pass on PR #5.
