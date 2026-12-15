---
title: "Master Risk Register (`ed-state-client`)"
tags: ["risk", "architecture", "boehm-up", "ed-state-client", "rfc-0001", "rfc-0002", "rfc-0003"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
---

# Master Risk Register (`ed-state-client`)

Governed by Barry Boehm's Software Risk Taxonomy ($RE = P \times I$, where $P \in [1..5]$ is Probability and $I \in [1..5]$ is Impact) and Unified Process Inception Discipline.

- **Critical ($RE \ge 16$):** Architectural blocker; requires immediate spike/mitigation prior to construction.
- **Moderate ($9 \le RE \le 15$):** Monitored actively; concrete mitigation required in Elaboration.
- **Low ($RE < 9$):** Documented; managed via standard procedural and CI checks.

---

## 1. Active Risk Register (Ranked by Risk Exposure)

| ID | Risk Description | Source RFC | $P$ | $I$ | $RE$ | Severity | Status | Mitigation & Verification Plan |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| **RISK-01** | **Empirical Corpus Sample Bias:** Early harvested gameplay sessions in `corpus_cache.db` may lack rare flight regimes (SRV, Ship-Launched Fighter, Multicrew, Thargoid combat, Odyssey on-foot), causing zero-count fidelity scores or false-positive candidate mutexes. | RFC 0001 §3.2–3.4 | 4 | 3 | **12** | Moderate | `active` | Enforce HITL curation (`rules/mutex_specs.toml` is never auto-mutated; empirical miner only suggests candidates or flags contradictions). Support declarative overrides in `rules/overrides.toml` and future Bayesian smoothing once larger corpora accumulate. |
| **RISK-02** | **Upstream `ed-models` Breaking Schema / AST Refactor:** A minor/major bump in `ed-models` could rename base classes, alter type annotations (`Union` vs `\|`), or reorganize submodules, breaking `ed-schema-catalog` AST reflection and cascading across Pipelines 3–5. | RFC 0001 §3.1, RFC 0002 §4.2 | 3 | 4 | **12** | Moderate | `active` | Strict Stage 1 version lock (`INV-DET-04`), fail-fast on unparseable annotations, dedicated `chore/sync-ed-models-vX.Y.Z` upgrade branches, and comprehensive unit tests on `ed-schema-catalog` extractors. |
| **RISK-03** | **Multi-Package UV Workspace & Wheel Leakage Complexity:** Managing 6 sibling dev packages under `tools/*` (`ed-data-sync` + 5 pipelines) risks misconfigured `pyproject.toml` wheel builds leaking `tools/`, `data/derived/`, or dev CLIs into the published `ed-state-client` wheel, or slowing CI sync. | RFC 0001 §4, RFC 0002 §5.1 | 3 | 4 | **12** | Moderate | `active` | Dedicated `wheel-isolation` GitHub Actions job (`INV-BND-03`) building `.whl` and asserting archive contents via `zipfile`; `.importlinter` `runtime_tools_isolation` (`INV-BND-01`); explicit `[tool.hatch.build.targets.wheel]` targeting only `src/ed_state_client/`. |
| **RISK-04** | **Accidental Binary Snapshot or Host-Path Leakage to Git:** A developer or misconfigured tool could accidentally commit a multi-hundred-MB `.local/data/snapshots/*.db` file or embed local `origin_uri` / `pulled_at_utc` fields into `data/derived/*.json`. | RFC 0002 §6.3.1, RFC 0003 §6.1 | 2 | 5 | **10** | Moderate | `active` | Three-layer defense: `.pre-commit-config.yaml` binary blocker, runtime `git check-ignore -q .local/data` pre-flight inside `ed-data-sync pull` (`INV-STG-01/02`), and `tests/architecture/test_derivation_invariants.py` rejecting forbidden local-only keys in `data/derived/**/*.json` (`INV-DET-03`). |
| **RISK-05** | **Stale or Contradictory Curated Rule Specs (`rules/*.toml`):** Hand-authored mutex groups (`mutex_specs.toml`) or companion-snapshot reset mappings (`hydration_rules.toml`) could conflict with actual Frontier game behavior, causing silent state corruption in future reducers. | RFC 0001 §3.4–3.5 | 2 | 5 | **10** | Moderate | `active` | `ed-mutex-resolver` fails fast if empirical co-occurrence contradicts any declared mutex group; `ed-hydration-mapper` flags unmapped companion snapshots in `*_review.md` for PR-gated HITL inspection. |
| **RISK-06** | **SQLite WAL Contention / Torn Snapshot Reads During Live Capture:** Pulling `corpus_cache.db` while `ed-smoke-harness` is actively writing could cause lock errors or corrupted copies if naive file copy (`cp`) is used. | RFC 0003 §6.2 | 3 | 3 | **9** | Moderate | `active` | Strictly forbid raw `cp` for SQLite; `sqlite_backup` adapter opens origins read-only (`file:<origin>?mode=ro`) and uses `sqlite3.Connection.backup()` into a `.tmp` file before atomic rename (`INV-STG-03`). |
| **RISK-07** | **Cross-Platform Determinism Drift:** Subtle differences in float rounding, JSON key ordering, or CRLF/LF line endings across machines or Python patch versions could cause spurious CI `check` drift failures. | RFC 0002 §4.1 | 2 | 3 | **6** | Low | `active` | Enforce `sort_keys=True`, explicit `newline="\n"`, fixed float rounding precision (e.g., 6 decimal places), zero wall-clock timestamps (`INV-DET-02`), and idempotency unit tests running two consecutive `build` passes. |
| **RISK-08** | **Local Disk Exhaustion in `.local/data/snapshots/`:** Repeated `ed-data-sync pull` runs as `corpus_cache.db` grows over months could consume gigabytes of local disk space if old snapshots are never pruned. | RFC 0003 §5 | 3 | 2 | **6** | Low | `active` | Implement `uv run ed-data-sync prune [--keep N]` with `default_retention_count = 5` in `sources.toml` (never deleting the active snapshot) and display total snapshot disk usage in `ed-data-sync list`. |

---

## 2. Retired Risks

*(None yet — risks move here with resolving commit/PR links upon verified mitigation.)*

---

## 3. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [RFC 0003: Staging & Snapshot Acquisition Controller (`ed-data-sync`)](../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md)
- [ADR 0001: Automated Enforcement of Derivation Pipeline and Staging Invariants](../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md)
