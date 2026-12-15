---
title: "ADR 0001: Automated Enforcement of Derivation Pipeline and Staging Invariants"
status: "Accepted"
tags: ["adr", "architecture", "governance", "ci", "import-linter", "pytest", "rfc-0001", "rfc-0002", "rfc-0003"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
---

# ADR 0001: Automated Enforcement of Derivation Pipeline and Staging Invariants

## 1. Context & Problem Statement

`ed-state-client` adopts three foundational architectural RFCs:

- **[RFC 0001](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md):** 5-pipeline deterministic derivation ecosystem (`ed-schema-catalog`, `ed-corpus-miner`, `ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`).
- **[RFC 0002](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md):** Canonical 5-stage derivation blueprint, repo-wide `data/derived/` and `docs/reference/derived/` contracts, provenance carry-over, and HITL review gates.
- **[RFC 0003](../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md):** Staging & Snapshot Acquisition Controller (`tools/ed-data-sync/`), pluggable adapters, `.local/data/` isolation, and `manifest.json` metadata contracts.

Without automated verification, architectural invariants inevitably erode over time: developers accidentally import `tools/*` from `src/`, hand-edit derived JSON/Markdown files, embed wall-clock timestamps that break determinism, or accidentally commit large `.db` snapshots to Git.

This ADR derives the complete set of machine-verifiable invariants from RFCs 0001–0003 and establishes **how each invariant is enforced** across `.importlinter`, `tests/architecture/`, `scripts/verify.py`, `.pre-commit-config.yaml`, and `.github/workflows/ci.yml`.

---

## 2. Decision Drivers

1. **Zero Manual Policing:** Every structural, packaging, determinism, and hygiene rule must be verified automatically by `uv run python scripts/verify.py` (which `.github/workflows/ci.yml` executes on every PR and `main` push).
2. **Offline CI Guarantee:** Every CI gate must run 100% offline with zero `.local/data/` files, zero external database connections, and zero live HTTP calls.
3. **Fail-Fast Diagnostics:** Violations must report exact file paths, offending imports, or byte-level diffs rather than opaque failures.
4. **Phased Rollout:** Enforcement gates must be structured cleanly so base repository hygiene tests pass immediately on the empty scaffold and pipeline-specific `check` gates activate automatically as each `tools/*` package is implemented.

---

## 3. Master Invariant-to-Enforcement Matrix

### 3.1 Boundary & Packaging Invariants (RFC 0001 & RFC 0002)

| ID | Invariant | Source | Enforcement Mechanism | Execution Point |
| :--- | :--- | :--- | :--- | :--- |
| **INV-BND-01** | **Zero Runtime-to-Tools Coupling:** `src/ed_state_client/` must never import any package under `tools/*` (`ed_data_sync`, `ed_schema_catalog`, `ed_corpus_miner`, `ed_fidelity_matrix`, `ed_mutex_resolver`, `ed_hydration_mapper`). | RFC 0002 §4.5 | `.importlinter` contract (`runtime_tools_isolation`) + `tests/architecture/test_derivation_invariants.py` AST scan. | `scripts/verify.py` & CI |
| **INV-BND-02** | **Zero Cross-Pipeline Code Imports:** Sibling derivation packages under `tools/*` must never import each other directly; they compose **only** through frozen Tier-2 JSON in `data/derived/`. | RFC 0001 §1, RFC 0002 §7 | `.importlinter` contract (`pipeline_package_isolation`) + AST import test in `tests/architecture/`. | `scripts/verify.py` & CI |
| **INV-BND-03** | **Zero Wheel Leakage:** The built `ed-state-client` wheel must ship **only** `ed_state_client/` (including optional `_generated/`), never `tools/`, `data/derived/`, `.local/`, or dev-only `[project.scripts]` CLI entrypoints. | RFC 0002 §4.5, §5.1 | `tests/architecture/test_wheel_isolation.py` inspecting `pyproject.toml` wheel targets + CI wheel-build inspection (`uv build --wheel` + `zipfile` member check). | CI & `scripts/verify.py` |
| **INV-BND-04** | **Single Dependency SSoT (`ed-models`):** `ed-models` is pinned solely in root `pyproject.toml` (never in `tools/ed-data-sync/sources.toml`). | RFC 0003 §2.1 | `tests/architecture/test_staging_invariants.py` parsing `sources.toml` and asserting no Python package dependency entries exist. | `pytest tests/architecture/` |

### 3.2 Determinism, Provenance, & Drift Invariants (RFC 0001 & RFC 0002)

| ID | Invariant | Source | Enforcement Mechanism | Execution Point |
| :--- | :--- | :--- | :--- | :--- |
| **INV-DET-01** | **Byte-for-Byte Drift Gate:** Committed artifacts in `data/derived/`, `docs/reference/derived/`, and `src/ed_state_client/_generated/` must match fresh derivation output byte-for-byte (catches stale or hand-edited files). | RFC 0002 §4.1, §4.6, §4.7 | Registered CLI read-only gates (`uv run <tool-cli> check`) invoked by `scripts/verify.py` for every implemented pipeline. | `scripts/verify.py` & CI |
| **INV-DET-02** | **No Non-Deterministic Primitives in Synthesis:** Stage 4 synthesizers (`synthesizer.py`) must not call `datetime.now()`, `time.time()`, `uuid4()`, or `random.*` when emitting committed artifacts. | RFC 0002 §4.1, §6.3 | AST static audit in `tests/architecture/test_derivation_invariants.py` scanning `tools/*/src/*/synthesizer.py`. | `pytest tests/architecture/` |
| **INV-DET-03** | **Canonical JSON Provenance Envelope & Stripped Local Fields:** Every `data/derived/<pipeline>/*.json` file must be canonically sorted (`sort_keys=True`), include `schema_version`, `pipeline_name`, `upstream_versions`, `input_fingerprints`, `source_evidence`, and `payload`, and **must never** contain local-only keys (`origin_uri`, `origin_path`, `pulled_at_utc`, `relative_path`, `etag`). | RFC 0002 §6.3, §6.3.1 | `tests/architecture/test_derivation_invariants.py` schema & key-order validator over all `data/derived/**/*.json`. | `pytest tests/architecture/` |
| **INV-DET-04** | **Version-Lock Consistency Across Artifacts:** All `data/derived/**/*.json` artifacts referencing `ed-models` must declare the exact version pinned in root `pyproject.toml` and installed in `.venv`. | RFC 0002 §4.2, §6.3.1 | Stage 1 Gate inside each CLI `check` + cross-artifact consistency test in `tests/architecture/test_derivation_invariants.py`. | `scripts/verify.py` & CI |
| **INV-DET-05** | **Generated Markdown Banner & Location:** Every file under `docs/reference/derived/*.md` must contain the mandatory `<!-- GENERATED BY ... DO NOT EDIT BY HAND -->` header. | RFC 0002 §6.4 | `tests/architecture/test_derivation_invariants.py` checking every `.md` file in `docs/reference/derived/`. | `pytest tests/architecture/` |
| **INV-DET-06** | **Curated Rules Never Auto-Mutated (HITL):** Pipelines must never open `tools/*/rules/*.toml` in write mode (`"w"`, `"a"`, `write_text`, `write_bytes`). | RFC 0002 §6.5 | AST audit in `tests/architecture/test_derivation_invariants.py` + `git diff --exit-code tools/*/rules/` check after `check` runs. | `pytest tests/architecture/` |

### 3.3 Staging, Storage Hygiene, & Adapter Invariants (RFC 0003)

| ID | Invariant | Source | Enforcement Mechanism | Execution Point |
| :--- | :--- | :--- | :--- | :--- |
| **INV-STG-01** | **Zero Binary / Local Leaks to Git:** `.local/` must remain gitignored, `git ls-files .local/` must always be empty, and zero `.db` / `.sqlite` / `.json.gz` files may be tracked anywhere in Git. | RFC 0003 §6.1 | `.pre-commit-config.yaml` hook (block binary `.db`/`.sqlite`/`.gz` staging) + `tests/architecture/test_staging_invariants.py` (`git check-ignore -q .local/data` & `git ls-files` scan). | Pre-commit, `scripts/verify.py`, & CI |
| **INV-STG-02** | **Runtime `.gitignore` Pre-Flight Inside `ed-data-sync`:** `ed-data-sync pull` executes `git check-ignore -q .local/data` before writing any file and aborts non-zero if unignored. | RFC 0003 §6.1 | Unit test in `tools/ed-data-sync/tests/` verifying fail-fast behavior when `.gitignore` lacks `.local/`. | `pytest` |
| **INV-STG-03** | **Adapter-Safe Acquisition & No Live `cp`:** `sqlite_backup` adapter must open origins read-only (`?mode=ro`) and use `sqlite3.Connection.backup()`, write to `.tmp`, set `0o444`, and atomically rename. | RFC 0003 §6.2, §6.3 | Unit & integration tests in `tools/ed-data-sync/tests/` verifying read-only URI open, `0o444` mode bits, and atomic rename. | `pytest` |
| **INV-STG-04** | **Registry-Driven Adapter Dispatch & Schema Validation:** Every enabled source in `tools/ed-data-sync/sources.toml` must reference a registered `AcquisitionAdapter` name and valid `format`. | RFC 0003 §3.1 | `tests/architecture/test_staging_invariants.py` validating `sources.toml` against the registered adapter map. | `pytest tests/architecture/` |
| **INV-STG-05** | **Derivation Pipelines Never Pull Externally:** No module under `tools/ed-*/src/` (except `tools/ed-data-sync/`) may import `httpx`, `urllib`, `requests`, or call `sqlite3.Connection.backup()` / write to `.local/data/snapshots/`. | RFC 0002 §6.1, RFC 0003 §1 | AST static audit in `tests/architecture/test_derivation_invariants.py`. | `pytest tests/architecture/` |

### 3.4 Direct 1-to-1 Enforcement of RFC 0002 §4 Universal Invariants

To guarantee complete traceability against all seven non-negotiable rules in [RFC 0002 Section 4](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md#4-universal-invariants-non-negotiable-rules):

| RFC 0002 §4 Rule | Concrete Enforcement Implementation |
| :--- | :--- |
| **1. Byte-for-Byte Determinism** | `INV-DET-01` (`uv run <cli> check` byte comparison in CI) + `INV-DET-02` (AST scan forbidding `datetime.now`, `time.time`, `uuid4`, `random.*` in `synthesizer.py`) + `INV-DET-03` (`sort_keys=True` check on `data/derived/**/*.json`) + idempotency unit test verifying two consecutive `build` runs produce identical SHA-256 digests. |
| **2. Input Version Lock** | `INV-DET-04`: Stage 1 Gate in every CLI `check` asserts `pyproject.toml` pin == installed `ed-models` version == artifact `upstream_versions`, plus cross-artifact version-match test in `tests/architecture/test_derivation_invariants.py`. |
| **3. Strict Decision / Formatting Separation** | **`INV-UNI-03`:** AST & import-boundary test in `tests/architecture/test_derivation_invariants.py` asserting that `synthesizer.py` (Stage 4) **never** imports `extractors/*`, `resolvers/*`, `sqlite3`, or `rules/*.toml` parsers — it may import **only** immutable IR types and stdlib formatting/hashing modules. |
| **4. Formal CLI Only (No Ad-Hoc Stage Execution)** | **`INV-UNI-04`:** `tests/architecture/test_derivation_invariants.py` asserts that (a) every `tools/<pipeline>/pyproject.toml` registers a `[project.scripts]` CLI entrypoint supporting `build`, `check`, and `status`, and (b) **zero** internal stage files (`gate.py`, `extractors/*.py`, `resolvers/*.py`, `synthesizer.py`) contain an `if __name__ == "__main__":` execution block. |
| **5. Zero Runtime & Wheel Leakage** | `INV-BND-01` (`.importlinter` `runtime_tools_isolation` + AST scan) + `INV-BND-03` (`wheel-isolation` CI job building `.whl` and asserting zero `tools/`, `data/derived/`, `.local/`, or dev CLI entrypoints inside the archive). |
| **6. Non-`main` Generation & CI Drift Gate** | **`INV-UNI-06`:** (a) Every pipeline's `build` subcommand checks current Git branch and refuses to write on `main` unless `--allow-main` is explicitly passed; (b) `derivation-pipelines` CI job executes read-only `uv run <cli> check` and asserts `git status --porcelain` remains empty (zero mutations in CI). |
| **7. Zero Hand-Edits to Derived Outputs** | `INV-DET-01` (byte-for-byte `check` fails on any manual edit) + `INV-DET-05` (mandatory `<!-- GENERATED BY ... DO NOT EDIT BY HAND -->` banner check in `docs/reference/derived/*.md`). |

### 3.5 Directory Topology & Anti-Bleeding Invariants (RFC 0002 §5.1 & RFC 0003 §4)

| ID | Invariant | Source | Enforcement Mechanism | Execution Point |
| :--- | :--- | :--- | :--- | :--- |
| **INV-TOP-01** | **`tools/` Workspace Hygiene (No Loose Scripts or `tools/lib/`):** Every non-hidden entry inside `tools/` (excluding `.gitkeep`) must be a valid UV workspace package directory containing `pyproject.toml` (with `[project.scripts]`) and `src/<pkg_name>/`. Zero loose `.py` files and zero `tools/lib/` folders. | RFC 0002 §5.1 | `tests/architecture/test_derivation_invariants.py` directory topology scan. | `pytest tests/architecture/` & CI |
| **INV-TOP-02** | **`.local/data/` Staging Hygiene (Zero Orphan/Rogue Files):** `.local/data/` may contain **only** `manifest.json`, `snapshots/`, and `cache/`; every folder under `snapshots/` must match a registered source in `sources.toml`; every file inside `snapshots/<source>/` must be registered in `manifest.json` with `0o444` mode bits. No tool other than `ed-data-sync` may write to `manifest.json` or `snapshots/`. | RFC 0003 §4, §6.5 | `uv run ed-data-sync verify` runtime check + AST write-target scan in `tests/architecture/test_staging_invariants.py`. | Local `verify` & `pytest tests/architecture/` |
| **INV-TOP-03** | **`data/derived/` Output Hygiene:** Every file under `data/derived/` (excluding `.gitkeep`) must reside inside `data/derived/<pipeline_name>/` matching a real package under `tools/` and must be a `.json` file conforming to the RFC 0002 provenance envelope. | RFC 0002 §5.1, §6.3 | `tests/architecture/test_derivation_invariants.py` directory & envelope scan. | `pytest tests/architecture/` & CI |

---

## 4. Concrete Enforcement Architecture (Five Layered Gates)

```mermaid
flowchart LR
    L1["Layer 1: Pre-Commit\n(.pre-commit-config.yaml)\nBlock .db/.gz, Ruff, TOML/YAML"] --> L2["Layer 2: Import-Linter\n(.importlinter)\nHexagonal + Zero tools/* coupling"]
    L2 --> L3["Layer 3: Static Typing & Lint\n(mypy --strict + ruff)\nsrc/ + tools/*/src/ + tests/"]
    L3 --> L4["Layer 4: Architecture Pytest\n(tests/architecture/)\nAST audits, JSON envelope, .gitignore"]
    L4 --> L5["Layer 5: CLI Drift & Wheel CI\n(scripts/verify.py + ci.yml)\n5x <cli> check + wheel contents check"]
```

1. **Layer 1 — Pre-Commit (`.pre-commit-config.yaml`):** Fast local guard preventing accidental staging of `.db`/`.sqlite`/`.json.gz` files and enforcing Ruff formatting + valid TOML/YAML syntax before commit.
2. **Layer 2 — Import-Linter (`.importlinter`):** Enforces all 5 Hexagonal Architecture contracts on `ed_state_client` plus `runtime_tools_isolation` and `pipeline_package_isolation`.
3. **Layer 3 — Static Typing & Linting (`mypy --strict` + `ruff`):** Runs across `src/`, `tools/*/src/`, and `tests/` so dev-only derivation packages maintain the same strict typing quality as the runtime library.
4. **Layer 4 — Pytest Architecture Suite (`tests/architecture/`):**
   - `test_boundaries.py` (existing Hexagonal boundary checks)
   - `test_derivation_invariants.py` (`INV-BND-01/02`, `INV-DET-02..06`, `INV-STG-05`, `INV-UNI-03/04`, `INV-TOP-01/03`)
   - `test_staging_invariants.py` (`INV-BND-04`, `INV-STG-01/04`, `INV-TOP-02`)
   - `test_wheel_isolation.py` (`INV-BND-03`)
5. **Layer 5 — Independent GitHub Actions CI Checks (`.github/workflows/ci.yml`) & `scripts/verify.py`:** Locally, `uv run python scripts/verify.py` executes all checks in one command. In GitHub Actions, `.github/workflows/ci.yml` splits verification into **four independent, parallel jobs** so Derivation Pipelines and `ed-data-sync` Staging appear as separate, individually inspectable status checks on every PR.

### 4.1 Independent GitHub Actions Status Checks (`.github/workflows/ci.yml`)

| GitHub Job ID | Display Name in GitHub PR Checks | Scope & Commands Executed | Enforced Invariants |
| :--- | :--- | :--- | :--- |
| `hexagonal-core` | **Hexagonal Core & Quality Gates** | `ruff check`, `mypy --strict`, `lint-imports`, and `tests/architecture/test_boundaries.py` + runtime unit tests. | Hexagonal contracts, `INV-BND-01`, `INV-BND-02` |
| `derivation-pipelines` | **Derivation Pipelines & Drift Gates** | `pytest tests/architecture/test_derivation_invariants.py` + read-only `uv run <tool-cli> check` for every implemented derivation pipeline under `tools/`. | `INV-DET-01`–`INV-DET-06`, `INV-UNI-03/04/06`, `INV-TOP-01/03`, `INV-STG-05` |
| `staging-data-sync` | **Staging (`ed-data-sync`) & Hygiene Gates** | `pytest tests/architecture/test_staging_invariants.py`, `git check-ignore -q .local/data`, zero tracked `.db`/`.sqlite`/`.gz` check, and `tools/ed-data-sync` unit tests (when present). | `INV-BND-04`, `INV-STG-01`–`INV-STG-04`, `INV-TOP-02` |
| `wheel-isolation` | **Wheel Packaging Isolation** | `uv build --wheel` + `pytest tests/architecture/test_wheel_isolation.py` inspecting the built `.whl` zip archive for zero `tools/`, `data/derived/`, `.local/`, or dev CLI leakage. | `INV-BND-03` |

---

## 5. Consequences

### Positive
- **Zero Drift Across Releases:** Upgrading `ed-models` or editing `rules/*.toml` without regenerating artifacts immediately fails CI with an exact diff.
- **Zero Accidental Data Leaks:** Binary `.db` snapshots and host paths (`origin_uri`, `pulled_at_utc`) are blocked at both pre-commit and pytest levels.
- **Self-Scaling:** As each of the 5 pipelines under `tools/` is implemented, `tests/architecture/` and `scripts/verify.py` automatically cover it with zero manual CI rewrites.

### Trade-Offs
- **Slightly Longer Local Verification:** Running `scripts/verify.py` adds ~1–2 seconds for AST invariant scans and CLI `check` gates (acceptable because all CI `check` gates are 100% offline in memory).
- **Strict Discipline on Synthesizers:** Developers cannot casually add `datetime.now()` to derived JSON/Markdown outputs — intentional by design to preserve determinism.

---

## 6. Next Steps (Implementation Sequence)

Upon approval of ADR 0001:

1. Implement the baseline enforcement suite (`tests/architecture/test_derivation_invariants.py`, `test_staging_invariants.py`, `test_wheel_isolation.py`, `.importlinter` extensions, `.pre-commit-config.yaml` binary-file guard, and `scripts/verify.py` pipeline-check hook) so the guardrails are active **before** writing `tools/ed-data-sync/` or Pipeline 1.
2. Proceed with `tools/ed-data-sync/` (RFC 0003) and Layer 1 pipelines (`ed-schema-catalog`, `ed-corpus-miner`).
