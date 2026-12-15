---
title: "SDD 0001: `tools/ed-data-sync/` Staging & Snapshot Acquisition Controller"
tags: ["sdd", "architecture", "ed-data-sync", "staging", "sqlite", "manifest"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0002_ed_data_sync_staging_controller_architecture.md"
---

# SDD 0001: `tools/ed-data-sync/` Staging & Snapshot Acquisition Controller

## 1. Executive Summary

This Software Design Document (SDD) defines the exact file layout, module interfaces, data models, SQLite backup mechanics, CLI commands, and automated test suite for **`tools/ed-data-sync/`** in `ed-state-client`.

---

## 2. Package Layout (`tools/ed-data-sync/`)

```text
tools/ed-data-sync/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-data-sync` CLI
├── sources.toml                         # Declarative registry of external empirical data sources
├── src/
│   └── ed_data_sync/
│       ├── __init__.py
│       ├── models.py                    # Frozen dataclasses: SourceSpec, AdapterMetadata, SnapshotRecord, Manifest
│       ├── registry.py                  # Loads & validates sources.toml via stdlib tomllib
│       ├── adapters/
│       │   ├── __init__.py              # AcquisitionAdapter Protocol + ADAPTER_REGISTRY dispatch
│       │   └── sqlite_backup.py         # Phase 1 SqliteBackupAdapter (read-only URI + sqlite3.backup())
│       ├── manifest.py                  # Atomic JSON read/write, sha256 hashing, chmod 444, verify, prune
│       ├── controller.py                # StagingController orchestrating gitignore gate, pull, select, verify, prune
│       └── cli.py                       # `uv run ed-data-sync pull | list | select | verify | prune`
└── tests/
    ├── test_registry.py                 # sources.toml parsing, env var overrides, unknown adapter fail-fast
    ├── test_sqlite_backup.py            # Live WAL SQLite online backup, table check, version & timestamp extraction
    └── test_controller.py               # gitignore gate, chmod 444, sha256 verify, orphan detection, select, prune
```

---

## 3. Core Data Models (`models.py`)

All models are `@dataclass(frozen=True, slots=True)`:

- **`SourceSpec`:** `name`, `description`, `adapter`, `format`, `default_origin`, `origin_env_var`, `required_tables: tuple[str, ...]`, `primary_table: str | None`, `timestamp_column: str | None`, `version_column: str | None`, `min_producer_version: str | None`, `enabled: bool`.
- **`AdapterMetadata`:** `row_count: int | None`, `producer_versions: tuple[str, ...]`, `min_timestamp_utc: str | None`, `max_timestamp_utc: str | None`, `etag: str | None = None`.
- **`SnapshotRecord`:** All 14 canonical fields defined in RFC 0003 Section 4.1 (`snapshot_id`, `source`, `adapter`, `format`, `sha256`, `row_count`, `producer_versions`, `min_timestamp_utc`, `max_timestamp_utc`, `size_bytes`, `origin_uri`, `relative_path`, `pulled_at_utc`, `etag`).
- **`Manifest`:** `manifest_version: str` (`"1.0"`), `active: dict[str, str]`, `snapshots: tuple[SnapshotRecord, ...]`.

---

## 4. `sources.toml` Configuration

```toml
[staging]
data_root = ".local/data"
manifest_path = ".local/data/manifest.json"
default_retention_count = 5

[sources.corpus_cache]
description = "Raw /api/v1/events/query payloads harvested by ed-smoke-harness"
adapter = "sqlite_backup"
format = "sqlite"
default_origin = "../ed-integration-smoke/.local/db/corpus_cache.db"
origin_env_var = "ED_CORPUS_CACHE_DB"
required_tables = ["raw_telemetry_events"]
primary_table = "raw_telemetry_events"
timestamp_column = "timestamp"
version_column = "producer_version"
min_producer_version = "1.1.0"
enabled = true

[sources.diagnostics]
description = "Hydrated observations and fallback anomalies from ed-smoke-harness"
adapter = "sqlite_backup"
format = "sqlite"
default_origin = "../ed-integration-smoke/.local/db/diagnostics.db"
origin_env_var = "ED_DIAGNOSTICS_DB"
required_tables = ["sessions", "hydrated_observations"]
primary_table = "hydrated_observations"
timestamp_column = "observed_at"
version_column = "telemetry_version"
min_producer_version = "1.1.0"
enabled = false
```

---

## 5. Acquisition & Staging Mechanics

### 5.1 Pre-Flight `.gitignore` Gate (`INV-STG-01/02`)
Before any `pull` writes to disk:
1. Run `git check-ignore -q .local/data` from repository root (when `.git` exists).
2. Abort with a clear `StagingError` (exit code 1) if `.local/data` is not ignored.

### 5.2 `SqliteBackupAdapter` (`adapters/sqlite_backup.py`)
1. Resolve origin path: explicit `--origin` CLI override > `os.environ.get(source.origin_env_var)` > `(repo_root / source.default_origin).resolve()`.
2. Verify origin file exists; open read-only via `sqlite3.connect(f"file:{origin_path}?mode=ro", uri=True, timeout=10.0)`.
3. Open `dest_tmp` via `sqlite3.connect(dest_tmp)` and execute `src_conn.backup(dst_conn)`.
4. Close `src_conn` immediately; inspect `dest_tmp`:
   - Assert every table in `source.required_tables` exists in `sqlite_master`.
   - Query `COUNT(*)`, `MIN(<timestamp_column>)`, `MAX(<timestamp_column>)`, and `DISTINCT <version_column>` (excluding `NULL`) from `source.primary_table`.
   - Return `AdapterMetadata`.

### 5.3 Immutability, Hashing, & Atomic Registration (`manifest.py`)
1. Compute streaming `sha256` digest and `size_bytes` of `dest_tmp`.
2. Build deterministic filename: `<YYYY-MM-DDTHHMMSSZ>_v<ver>_<sha8>.db` (or `<YYYY-MM-DDTHHMMSSZ>_<sha8>.<ext>` when no version is present) and `snapshot_id = f"{source.name}_{ts_compact}_{sha8}"`.
3. Set `os.chmod(dest_tmp, 0o444)` and atomically `dest_tmp.replace(final_path)` inside `.local/data/snapshots/<source>/`.
4. Atomically update `.local/data/manifest.json` (write `.manifest.json.tmp` with `indent=2, sort_keys=True` -> `replace()`), setting `active[source.name] = snapshot_id`.

### 5.4 Verification (`verify`) & Pruning (`prune`)
- **`verify`:** Checks `.gitignore` gate, asserts `.local/data/` contains only `{manifest.json, snapshots, cache}`, asserts every directory under `snapshots/` is a declared source in `sources.toml`, asserts zero orphan files exist in `snapshots/<source>/`, and verifies `sha256` + `0o444` mode bits on every registered snapshot.
- **`prune --keep N`:** Groups snapshots by source, preserves the `active` snapshot plus the newest `N` snapshots, `chmod 0o644` before `unlink()` on expired files, and rewrites `manifest.json` atomically.

---

## 6. Root `pyproject.toml` Update

Add UV workspace declaration to root `pyproject.toml`:

```toml
[tool.uv.workspace]
members = ["tools/*"]
```

Root `[tool.hatch.build.targets.wheel]` remains strictly `packages = ["src/ed_state_client"]` (verified automatically by `tests/architecture/test_wheel_isolation.py`).

---

## 7. Verification Plan

1. `uv sync --all-extras` installs `ed-data-sync` in workspace `.venv`.
2. `uv run pytest tools/ed-data-sync/tests/` passes all registry, `sqlite_backup`, `chmod 444`, `.gitignore` gate, `verify`, `select`, and `prune` unit tests.
3. `uv run python scripts/verify.py` passes all 41+ architecture tests, `mypy --strict`, `ruff`, and `lint-imports` (`6 kept, 0 broken`).
4. Live smoke test: `uv run ed-data-sync pull --source corpus_cache && uv run ed-data-sync list && uv run ed-data-sync verify` succeeds against `../ed-integration-smoke/.local/db/corpus_cache.db`.
5. All 4 independent GitHub Actions PR status checks pass (`Hexagonal Core`, `Derivation Pipelines`, `Staging (ed-data-sync)`, `Wheel Packaging Isolation`).
