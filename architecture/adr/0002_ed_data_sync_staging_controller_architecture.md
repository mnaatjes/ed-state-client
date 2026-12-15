---
title: "ADR 0002: Staging & Snapshot Acquisition Controller (`tools/ed-data-sync/`)"
status: "Proposed"
tags: ["adr", "architecture", "ed-data-sync", "staging", "manifest", "rfc-0003"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
---

# ADR 0002: Staging & Snapshot Acquisition Controller (`tools/ed-data-sync/`)

## 1. Context & Problem Statement

In [RFC 0003](../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md), `ed-state-client` decouples external empirical data acquisition from all five downstream derivation pipelines (`ed-schema-catalog`, `ed-corpus-miner`, `ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`).

Without a dedicated staging controller, derivation pipelines would either pull dynamically from live mutable databases (breaking reproducibility and bug bisection) or risk corrupting WAL-mode SQLite files during active `ed-smoke-harness` runs.

This ADR formalizes the concrete architectural decisions for implementing **`tools/ed-data-sync/`** as the first UV workspace dev-package in `ed-state-client`.

---

## 2. Decision Drivers

1. **Zero Wheel Leakage (`INV-BND-03`):** `ed-data-sync` must be an isolated UV workspace dev-package under `tools/ed-data-sync/` so its CLI (`ed-data-sync`) and dependencies never ship in the `ed-state-client` wheel.
2. **Minimal Dependency Footprint:** Use Python 3.13 stdlib (`sqlite3`, `tomllib`, `hashlib`, `argparse`, `json`, `pathlib`, `subprocess`) plus `rich` (already in dev tooling) for clean tabular `list`/`verify` output — zero heavy third-party frameworks.
3. **Pluggable Format Extensibility (YAGNI):** Implement a format-agnostic core controller dispatching via `AcquisitionAdapter` registry from `sources.toml`, shipping **`sqlite_backup`** in Phase 1 while allowing `file_copy` and `http_download` to plug in cleanly in Phase 2.
4. **Live-Writer Safety (`INV-STG-03`):** Acquire SQLite databases exclusively via `sqlite3.Connection.backup()` from a read-only URI (`file:<origin>?mode=ro`), never via filesystem `cp`.
5. **Zero Git Leaks (`INV-STG-01/02`):** Enforce `git check-ignore -q .local/data` before any write and mark every staged snapshot `chmod 444`.

---

## 3. Architectural Decisions

### 3.1 UV Workspace Integration
Root `pyproject.toml` declares:

```toml
[tool.uv.workspace]
members = ["tools/*"]
```

`tools/ed-data-sync/pyproject.toml` declares its own package (`ed-data-sync`, `src/ed_data_sync/`) and `[project.scripts]` entrypoint (`ed-data-sync = "ed_data_sync.cli:main"`), while root `[tool.hatch.build.targets.wheel]` remains strictly pinned to `["src/ed_state_client"]`.

### 3.2 Stdlib-First CLI & Core
`ed-data-sync` uses Python stdlib `argparse` for zero-overhead CLI dispatch (`pull`, `list`, `select`, `verify`, `prune`) and `sqlite3` + `tomllib` + `hashlib` for staging, keeping installation instant and deterministic.

### 3.3 Source Registry (`tools/ed-data-sync/sources.toml`)
- Primary active Phase 1 source: `corpus_cache` (`adapter = "sqlite_backup"`, `format = "sqlite"`, `required_tables = ["raw_telemetry_events"]`, `timestamp_column = "timestamp"`, `version_column = "producer_version"`, `min_producer_version = "1.1.0"`).
- Optional disabled Phase 1 source: `diagnostics` (`required_tables = ["sessions", "hydrated_observations"]`).
- `ed-models` is **strictly excluded** from `sources.toml` (remains pinned solely in root `pyproject.toml` per `INV-BND-04`).

### 3.4 Pluggable `AcquisitionAdapter` Protocol
The core controller dispatches by `source.adapter` name against an immutable adapter registry (`ADAPTER_REGISTRY: dict[str, AcquisitionAdapter]`). Phase 1 registers `SqliteBackupAdapter` (`"sqlite_backup"`). Unknown adapter names fail fast with a clear error listing registered adapters.

### 3.5 Strict `.local/data/` Hygiene (`INV-TOP-02`)
`ed-data-sync verify` asserts:
1. `.local/data` is gitignored (`git check-ignore -q .local/data`).
2. `.local/data/` contains only `manifest.json`, `snapshots/`, and `cache/`.
3. Every folder under `snapshots/` matches a registered source in `sources.toml`.
4. Every file under `snapshots/<source>/` is listed in `manifest.json`, has exact matching `sha256`, and has read-only permissions (`0o444`).

---

## 4. Consequences

### Positive
- Establishes the canonical UV workspace `tools/*` pattern for all 5 upcoming derivation pipelines.
- Immediately activates `INV-TOP-01`, `INV-STG-04`, and `staging-data-sync` CI unit tests on `mnaatjes/ed-state-client`.
- Guarantees reproducible, checksummed local snapshots for `ed-corpus-miner` without risking live WAL corruption or accidental Git commits.

### Trade-Offs
- Adds a tiny one-time `uv run ed-data-sync pull --source corpus_cache` step before local `ed-corpus-mine build` runs — intentional by design so derivation runs are always anchored to an immutable, auditable snapshot ID.

---

## 5. Related Documents

- [RFC 0003: Staging & Snapshot Acquisition Controller (`ed-data-sync`)](../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md)
- [ADR 0001: Automated Enforcement of Derivation Pipeline and Staging Invariants](0001_automated_enforcement_of_derivation_and_staging_invariants.md)
- [SDD 0001: `ed-data-sync` Staging Controller Design](../designs/0001_ed_data_sync_staging_controller_sdd.md)
