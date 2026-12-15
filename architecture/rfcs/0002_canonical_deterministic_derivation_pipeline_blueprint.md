---
title: "RFC 0002: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)"
tags: ["rfc", "architecture", "blueprint", "derivation-pipeline", "determinism", "static-analysis", "packaging"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# RFC 0002: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)

## 1. Purpose & Decoupling Principle

Across a multi-package software ecosystem, several distinct engineering problems require deriving structured, trustworthy artifacts *before* runtime — for example: inspecting upstream data schemas, mining empirical event histories into frozen profiles, auditing mutual-exclusivity rules, or synthesizing lookup tables and test contracts.

If each problem invents its own ad-hoc scripts, directory layouts, and storage habits, repositories quickly accumulate fragile `scripts/lib/` folders, untyped side effects, non-deterministic diffs, and dev-only dependencies leaking into shipped packages.

This RFC defines the **Canonical ("Ur") Deterministic Derivation Pipeline Architecture**: a **domain-agnostic structural blueprint** completely decoupled from any specific business logic. Every concrete derivation pipeline in the fleet (such as `ed-state-client` in [RFC 0001](0001_ed_state_client_deterministic_derivation_architecture.md), empirical corpus miners, or contract auditors) instantiates this single blueprint by plugging in its own inputs, rules, and output formats.

---

## 2. Canonical Five-Stage Pipeline Model

Every derivation pipeline is modeled as a **linear, unidirectional, offline compiler** wrapped behind a single formal CLI front door:

```mermaid
flowchart TD
    subgraph INPUTS["Frozen Inputs (Read-Only)"]
        I1["Primary Upstream Source\n(Pinned Package / Schema / Frozen Snapshot)"]
        I2["Declarative Domain Specs\n(Versioned TOML / YAML Rules)"]
        I3["Optional Local Working Data\n(.local/data/*.db — Never Committed)"]
    end

    subgraph PIPELINE["Dev-Only Derivation Package (tools/<pipeline-pkg>/ — Formal CLI)"]
        S0["Stage 0: Formal CLI Entrypoint\n(uv run <tool-cli> build | check | status)"]
        S1["Stage 1: Input & Version Gate\n(Verify pins, checksums, and input integrity)"]
        S2["Stage 2: Pure Extraction & Analysis\n(Read-only AST / reflection / query -> Immutable IR)"]
        S3["Stage 3: Deterministic Resolution\n(Apply rules, scoring, ranking, & invariant checks)"]
        S4["Stage 4: Pure Deterministic Synthesis\n(Canonical sort -> Emit bytes or diff in memory)"]
        S0 --> S1 --> S2 --> S3 --> S4
    end

    subgraph OUTPUTS["Derived Artifacts (Read-Only, Never Hand-Edited)"]
        O1["Machine-Readable Graph\n(data/derived/*.json)"]
        O2["Human Reference Docs\n(docs/reference/*.md)"]
        O3["Optional Runtime Tables\n(src/<pkg>/_generated/*.py)"]
    end

    subgraph GATES["CI & Architecture Gates (Read-Only)"]
        G1["Drift Gate: uv run <tool-cli> check"]
        G2["Contract & Invariant Tests\n(tests/architecture/)"]
    end

    I1 --> S1
    I2 --> S3
    I3 -.->|"Explicit --input flag only"| S2
    S4 --> O1
    S4 --> O2
    S4 --> O3
    O1 -.-> G2
    O3 -.-> G2
```

---

## 3. Sequential Stages: Inputs, Processes, & Outputs

Each stage has a strict **single responsibility** and communicates with the next stage via **immutable in-memory data structures** (Intermediate Representations / IRs). No stage may bypass the preceding stage.

| Stage | Inputs | Planned Processes | Outputs |
| :--- | :--- | :--- | :--- |
| **Stage 0: Formal CLI Entrypoint** | CLI subcommand (`build`, `check`, `status`) and explicit flags. | • Parse and validate CLI arguments.<br>• Enforce strict stage ordering (`1 -> 2 -> 3 -> 4`).<br>• Translate failures into clear, non-zero exit codes. | Structured exit code (`0` = pass, non-zero = gate/drift failure) and concise console summary. |
| **Stage 1: Input & Version Gate** | Declared dependency pins (`pyproject.toml`), installed package metadata, and/or frozen input artifact headers. | • Verify declared upstream versions match installed versions.<br>• Verify required declarative rule files exist and parse cleanly.<br>• Fail fast on any version mismatch or missing prerequisite. | Immutable `ValidatedInputManifest` (exact version strings & input fingerprints). |
| **Stage 2: Pure Extraction & Analysis** | `ValidatedInputManifest` + read-only primary source (AST/types, frozen JSON, or explicit local SQLite DB). | • Inspect source structures without executing runtime application code.<br>• Normalize extracted entities, fields, types, and structural relationships.<br>• Perform zero writes and zero domain/policy decisions. | Immutable `ExtractedCatalog` (normalized in-memory IR). |
| **Stage 3: Deterministic Resolution** | `ExtractedCatalog` + versioned declarative rule specs (overrides, constraints, invariants). | • Evaluate domain rules, constraints, and mutual-exclusivity checks.<br>• Perform all **scoring, weighting, and ranking** decisions.<br>• Explicitly flag unmapped items, conflicts, or rule violations. | Immutable `ResolvedModel` (final, decision-complete IR). |
| **Stage 4: Pure Deterministic Synthesis** | `ResolvedModel` + target output paths + execution mode (`build` vs. `check`). | • Canonically sort all keys, lists, and table rows.<br>• Render exact output bytes with **zero timestamps or random values**.<br>• In `build` mode: write artifacts atomically to disk.<br>• In `check` mode: compare rendered bytes in memory against committed files and fail on any diff. | Committed plain-text artifacts (JSON, Markdown, optional `_generated/` Python) or exact diff report. |

---

## 4. Universal Invariants (Non-Negotiable Rules)

Every concrete pipeline adopting this blueprint **must** satisfy all seven invariants:

1. **Byte-for-Byte Determinism:** Given identical inputs, running the pipeline twice on any machine or OS must produce byte-for-byte identical outputs. Never embed wall-clock timestamps, random UUIDs, or unsorted set iterations.
2. **Input Version Lock:** Every derived artifact must stamp the exact version (or content hash) of its upstream inputs. Stage 1 fails fast if the environment drifts from declared pins.
3. **Strict Decision/Formatting Separation:** All domain decisions, scoring, and ranking live exclusively in **Stage 3**. **Stage 4** is strictly a deterministic formatter that makes zero domain decisions.
4. **Formal CLI Only (No Ad-Hoc Stage Execution):** Developers and CI interact with the pipeline exclusively through its registered CLI (`uv run <tool-cli> build | check | status`), never by executing internal submodules directly.
5. **Zero Runtime & Wheel Leakage:** Shipped library code (`src/<pkg>/`) must never import from `tools/<pipeline-pkg>/`, and the published wheel must never include pipeline code or dev-only CLI entrypoints.
6. **Non-`main` Generation & CI Drift Gate:** Artifacts are generated locally on feature/chore branches and reviewed via PR. CI runs `check` mode (read-only, never auto-committing) on every PR and `main`, failing immediately if committed artifacts are stale or hand-edited.
7. **Zero Hand-Edits to Derived Outputs:** Derived artifacts are treated as read-only build outputs. Changes are made by updating upstream inputs, declarative rules, or pipeline logic and re-running `build`.

---

## 5. Canonical Directory Topology (Single & Multi-Pipeline)

To provide first-class, self-contained CLIs without leaking dev tooling into the published library wheel, every repository implementing this blueprint uses **UV Workspace Dev-Packages under `tools/`**.

### 5.1 Single-Pipeline vs. Multi-Pipeline Option

A repository may host **one** derivation package (`tools/<pipeline-pkg>/`) or **multiple sibling derivation packages** (`tools/*`) declared via `[tool.uv.workspace] members = ["tools/*"]`. In both cases, every pipeline shares the exact same repository-wide input, storage, output, and verification locations defined in Section 6:

```text
<repository-root>/
├── pyproject.toml                       # Root runtime package + [tool.uv.workspace] members = ["tools/*"]
├── src/
│   └── <runtime_pkg>/                   # Shipped runtime wheel (ZERO imports from tools/)
│       ├── _generated/                  # Optional, tiny, read-only derived lookup tables (never hand-edited)
│       └── core/                        # Hand-written domain logic consuming or verified against artifacts
├── tools/                               # Multi-pipeline dev-only workspace (never published to PyPI)
│   ├── <staging-controller>/            # Optional (RFC 0003): pulls external DBs -> `.local/data/snapshots/` + `manifest.json`
│   ├── <pipeline-a>/                    # e.g. ed-corpus-miner (reads registered snapshot from `manifest.json`)
│   │   ├── pyproject.toml
│   │   ├── rules/                       # Human-authored, versioned declarative rule specs (*.toml)
│   │   └── src/<pipeline_a>/            # cli.py, gate.py, extractors/, resolvers/, synthesizer.py
│   └── <pipeline-b>/                    # e.g. ed-state-derivation (registers `<cli-b>`)
│       ├── pyproject.toml
│       ├── rules/                       # Human-authored, versioned declarative rule specs (*.toml)
│       └── src/<pipeline_b>/
│           ├── cli.py                   # Stage 0: Formal CLI (`build`, `check`, `status`)
│           ├── gate.py                  # Stage 1: Input & Version Validator
│           ├── extractors/              # Stage 2: Pure read-only AST / snapshot / SQLite extractors
│           ├── resolvers/               # Stage 3: Rule evaluation, scoring, ranking, invariant checks
│           ├── synthesizer.py           # Stage 4: Pure deterministic byte emitter & `check` diff engine
│           └── storage/                 # Read-only adapters for registered `.local/data/snapshots/` DBs
├── data/
│   └── derived/                         # Common machine-readable JSON output root (committed, excluded from wheel)
│       ├── <pipeline_a>/                # Per-pipeline canonical JSON outputs & snapshots
│       └── <pipeline_b>/
├── docs/
│   └── reference/
│       └── derived/                     # Common human-readable Markdown output root (committed)
│           ├── <pipeline_a>_*.md
│           └── <pipeline_b>_*.md
├── tests/
│   ├── fixtures/                        # Small, deterministic plain-text test fixtures for offline CI
│   └── architecture/                    # Automated drift, version-lock, & invariant verification tests
└── .local/                              # Gitignored! Common local staging & working store
    └── data/
        ├── manifest.json                # Provenance index written by Staging Controller (RFC 0003)
        ├── snapshots/<source>/          # Immutable read-only snapshots (`chmod 444`)
        └── cache/                       # Per-pipeline disposable scratch caches (<pipeline_name>.db)
```

---

## 6. Standardized Repo-Wide Conventions (Predictable Coherence)

To guarantee that every pipeline inside a repository (such as `ed-state-client`) behaves identically and predictably, all RFC 0002 pipelines **must** conform to the following five common contracts.

### 6.1 Common Selection of Valid Input Data

A compliant derivation pipeline **never pulls data directly from external repositories, hosts, or live databases**. It may read **only** from these four approved local input classes:

1. **Pinned Upstream Packages / Schemas:** Installed read-only in `.venv` and version-locked against root `pyproject.toml`.
2. **Versioned Declarative Rule Specs:** Human-authored `.toml` (preferred) or `.yaml` files inside `tools/<pipeline-pkg>/rules/`.
3. **Frozen Upstream Derivation Artifacts:** Canonical JSON files emitted by another pipeline under `data/derived/<upstream_pipeline>/`.
4. **Registered Immutable Local Snapshots (Periodic Local `build` Only):** Checksummed snapshots under `.local/data/snapshots/<source>/` indexed in `.local/data/manifest.json` and staged by a dedicated Staging Controller ([RFC 0003](0003_staging_snapshot_acquisition_and_manifest_controller.md)). **Never** required by CI `check` mode.

**Strictly Forbidden Inputs:** Live network/HTTP calls, direct pulls from external repos or live mutable DBs, wall-clock timestamps (`datetime.now()`), unseeded randomness, or unregistered host paths.

### 6.2 Common Data Store Practices (Three-Tier Isolation)

Mutable operational data and version-controlled derived knowledge must never occupy the same directory:

| Storage Tier | Common Location | Committed to Git? | Access Mode & Format | Purpose |
| :--- | :--- | :---: | :--- | :--- |
| **Tier 1: Common Local Staging Store** | `.local/data/manifest.json`, `.local/data/snapshots/<source>/`, & `.local/data/cache/` | **No** (gitignored) | Snapshots are immutable (`chmod 444`) and opened read-only (`file:<path>?mode=ro`); verified via `sha256` in Stage 1. | Isolates heavy binary empirical snapshots staged by [RFC 0003](0003_staging_snapshot_acquisition_and_manifest_controller.md) from Git and from live external writers. |
| **Tier 2: Common Frozen Artifacts** | `data/derived/<pipeline_name>/` & `docs/reference/derived/` | **Yes** (read-only) | Canonical sorted JSON & Markdown. | Version-stamped, human-diffable outputs consumed by CI gates, architecture tests, docs, or downstream pipelines. |
| **Tier 3: Shipped Runtime Tables (Optional)** | `src/<runtime_pkg>/_generated/` | **Yes** (read-only) | Minimal typed Python constants. | Tiny, zero-dependency constant tables imported by runtime code when runtime enforcement is needed. |

### 6.3 Common Machine-Readable Output Location, Envelope, & Lineage Carry-Over

- **Location:** `data/derived/<pipeline_name>/<artifact>.json`
- **Format:** UTF-8 JSON, 2-space indentation, canonically sorted keys (`sort_keys=True`), trailing newline, zero wall-clock timestamps or random IDs.
- **Standard Envelope Schema:** Every emitted JSON artifact wraps its domain data in the same top-level provenance envelope so tests, humans, and downstream pipelines can inspect lineage uniformly:

```json
{
  "schema_version": "1.0",
  "pipeline_name": "<pipeline_name>",
  "upstream_versions": {
    "ed-models": "0.2.1"
  },
  "input_fingerprints": {
    "data/derived/ed_corpus_miner/empirical_profile.json": "sha256:...",
    "rules/mutex_specs.toml": "sha256:..."
  },
  "source_evidence": {
    "corpus_cache": {
      "snapshot_id": "corpus_cache_20261215T013000Z_e5f6a7b8",
      "adapter": "sqlite_backup",
      "format": "sqlite",
      "sha256": "e5f6a7b8...",
      "row_count": 14820,
      "producer_versions": ["1.1.0"],
      "min_timestamp_utc": "2026-12-14T01:56:21Z",
      "max_timestamp_utc": "2026-12-15T01:28:04Z"
    }
  },
  "payload": {}
}
```

#### 6.3.1 Metadata Evidence Carry-Over Protocol

To guarantee end-to-end bug reproducibility without an extra checkout service, every RFC 0002 pipeline propagates provenance metadata forward like a relay baton:

1. **Stage 1 (`Gate`) Captures & Verifies Evidence:**
   - When reading a **registered `.local/data/snapshots/` snapshot** (Class 4), Stage 1 verifies its `sha256` against `.local/data/manifest.json` and copies **only the deterministic evidence fields** defined in [RFC 0003 Section 4.1](0003_staging_snapshot_acquisition_and_manifest_controller.md#41-common-snapshot-metadata-parameters-manifestjson-contract) (`snapshot_id`, `source`, `adapter`, `format`, `sha256`, `row_count`, `producer_versions`, `min_timestamp_utc`, `max_timestamp_utc`) into `ValidatedInputManifest`. Local-only fields (`origin_uri`, `pulled_at_utc`, `relative_path`, `size_bytes`, `etag`) are **strictly stripped** so committed artifacts never leak host paths or break determinism.
   - When reading an **upstream Tier-2 JSON artifact** (Class 3), Stage 1 computes its `sha256` into `input_fingerprints` **and** inherits (merges) the upstream artifact's `upstream_versions` and `source_evidence` dictionaries. If two upstream artifacts declare conflicting versions for the same upstream package or snapshot, Stage 1 **fails fast**.
   - When reading **declarative rule specs** (Class 2), Stage 1 records each file's `sha256` in `input_fingerprints`.
2. **Stage 4 (`Synthesizer`) Stamps the Envelope:**
   - Stage 4 writes the merged `upstream_versions`, `input_fingerprints`, and `source_evidence` into the output JSON header with canonically sorted keys.
3. **Result (Self-Describing Reproduction):**
   - Any final artifact (such as `property_event_matrix.json` or `mutex_matrix.json`) is 100% self-describing: a developer investigating a bug can read `source_evidence.corpus_cache.snapshot_id` directly from the committed JSON, run `uv run ed-data-sync select <snapshot_id>`, and reproduce the exact derivation deterministically.

### 6.4 Common Markdown Output Location & Format

- **Location:** `docs/reference/derived/<artifact>.md`
- **Format:** Standard Markdown tables with canonically sorted rows, YAML frontmatter pinned to deterministic release metadata (never `datetime.now()`), and a mandatory top-of-file banner:

```markdown
<!-- GENERATED BY `uv run <tool-cli> build` — DO NOT EDIT BY HAND -->
```

### 6.5 Common Human-Verification Gate (HITL Review Protocol)

When a pipeline discovers **new candidates, unmapped properties, or rule contradictions** (such as an empirical corpus contradicting a declared mutex rule):

1. **Never Auto-Mutate Curated Rules:** Pipelines must **never** silently edit `tools/<pipeline-pkg>/rules/*.toml`.
2. **Emit a Deterministic Review Section / Report:** Surface all unmapped items, candidate discoveries, and rule conflicts in a dedicated, sorted review summary (console output and/or `docs/reference/derived/<pipeline>_review.md`).
3. **PR-Gated Approval:** On a non-`main` branch, a human reviews the diff, deliberately updates `rules/*.toml` or reducers if needed, re-runs `uv run <tool-cli> build`, and confirms `uv run <tool-cli> check` passes before merging to `main`.

---

## 7. Chaining Multiple Derivation Pipelines

When a repository runs **multiple sibling derivation pipelines** under `tools/*`, external data acquisition is isolated in the **Staging Controller ([RFC 0003](0003_staging_snapshot_acquisition_and_manifest_controller.md))**, and derivation pipelines compose cleanly **only through Tier 2 Frozen JSON Artifacts** in `data/derived/<pipeline_name>/`:

```mermaid
flowchart LR
    EXT["External Source DB"] -->|"Periodic Sync (RFC 0003)"| SYNC["Staging Controller\n(uv run <sync-cli> pull)"]
    SYNC -->|"Immutable Snapshot + sha256"| DB[".local/data/\nmanifest.json + snapshots/"]
    DB -->|"Registered Snapshot Read"| P1["Pipeline A:\nEmpirical Miner\n(uv run <miner-cli> build)"]
    P1 -->|"Emits Frozen Snapshot"| F1["data/derived/<miner>/\nempirical_profile.json\n(Committed, Versioned)"]
    F1 -->|"Frozen Read-Only Input"| P2["Pipeline B:\nBuild-Time Synthesizer\n(uv run <synth-cli> build | check)"]
    UP["Pinned Upstream Schema"] --> P2
    RU["Curated Rule Specs\n(tools/.../rules/*.toml)"] --> P2
    P2 -->|"Deterministic Output"| F2["data/derived/<synth>/\n& docs/reference/derived/"]
```

This decoupling guarantees that:

- **Staging (`<sync-cli>`)** owns all external source access, backups, and snapshot history — derivation pipelines never touch external repos.
- **Pipeline A** runs periodically against verified, immutable local snapshots without ever requiring those databases in CI.
- **Pipeline B** remains 100% offline, fast, and deterministic in CI because it only reads frozen, versioned inputs.
- **Human verification (Section 6.5)** sits explicitly between empirical discovery and curated domain rules.

---

## 8. Conformance Checklist for Concrete Pipelines

Any future RFC or ADR proposing a concrete derivation pipeline must declare compliance with RFC 0002 by specifying:

1. **Workspace Package & CLI Name:** Exact `tools/<pipeline-pkg>/` path and `<tool-cli>` subcommands (`build`, `check`, `status`).
2. **Valid Input Manifest:** Which of the 4 approved local input classes (Section 6.1) the pipeline consumes.
3. **Stage 1–4 Mapping:** Concrete inputs, IRs, resolution rules, and synthesized outputs for each stage.
4. **Standard Output & Storage Paths:** Exact paths under `data/derived/<pipeline_name>/`, `docs/reference/derived/`, optional `src/<runtime_pkg>/_generated/`, and `.local/data/`.
5. **Human-Verification Trigger:** What discoveries/contradictions surface to the Section 6.5 HITL review gate.
6. **CI Gate Command:** The exact read-only `uv run <tool-cli> check` command wired into CI and `tests/architecture/`.

---

## 9. Related Documents

- [RFC 0003: Staging & Snapshot Acquisition Controller (`ed-data-sync`)](0003_staging_snapshot_acquisition_and_manifest_controller.md)
- [Note 0014: Schema-Driven Development](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0014_schema_driven_development_invariants.md)
- [Note 0015: Build-Time Derivation Pipelines](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0015_build_time_derivation_pipelines_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/notes/0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](https://github.com/mnaatjes/ed-integration-smoke/blob/main/architecture/reference/derivation_architecture_glossary.md)
- [RFC 0001: `ed-state-client` Deterministic Derivation Architecture (Concrete Instantiation)](0001_ed_state_client_deterministic_derivation_architecture.md)
