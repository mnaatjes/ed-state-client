---
title: "SDD 0004: Pipeline 3 — `tools/ed-fidelity-matrix/` Implementation Design"
tags: ["sdd", "architecture", "ed-fidelity-matrix", "layer-2", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0005_ed_fidelity_matrix_pipeline_architecture.md"
---

# SDD 0004: Pipeline 3 — `tools/ed-fidelity-matrix/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the package layout, immutable IR models, Stage 1–4 modules, declarative `rules/overrides.toml` format, output artifact schemas, and verification suite for **Pipeline 3 (`tools/ed-fidelity-matrix/`)**.

---

## 2. Package Layout (`tools/ed-fidelity-matrix/`)

```text
tools/ed-fidelity-matrix/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-fidelity-matrix` CLI
├── rules/
│   └── overrides.toml                   # Declarative Class-2 rules: ignored_properties, primary_overrides, mapped_state_paths
├── src/
│   └── ed_fidelity_matrix/
│       ├── __init__.py
│       ├── models.py                    # Frozen IRs: OverrideRules, ValidatedInputs, CandidateWriterInput, EmpiricalMetric, ScoredWriter, PropertyRanking, ResolvedMatrix
│       ├── gate.py                      # Stage 1: Lock root pyproject ed-models == schema_catalog, fingerprint Layer 1 JSONs + overrides.toml, propagate source_evidence
│       ├── extractors/
│       │   ├── __init__.py
│       │   └── foundation_loader.py     # Stage 2: Load property_writers from schema_catalog.json & event_stats/snapshot_stats from empirical_profile.json
│       ├── resolvers/
│       │   ├── __init__.py
│       │   └── fidelity_scorer.py       # Stage 3: Composite scoring, override validation, deterministic primary/fallback ranking, *unmapped* tagging
│       ├── synthesizer.py               # Stage 4: Strictly pure JSON + dual Markdown emitter & offline byte-for-byte check (INV-UNI-03)
│       └── cli.py                       # Stage 0: `uv run ed-fidelity-matrix build [--allow-main] | check | status`
└── tests/
    ├── test_gate.py                     # Version lock check, input fingerprinting, source_evidence propagation
    ├── test_scorer.py                   # Composite score math, tie-breakers, snapshot vs journal matching, override validation
    └── test_synthesizer_and_cli.py      # Determinism, offline check drift detection, INV-UNI-06 non-main guard
```

---

## 3. Declarative Rules (`rules/overrides.toml`)

```toml
[ignored_properties]
# Universal telemetry envelope keys, not domain state properties
names = ["event", "timestamp"]

[primary_overrides]
# Explicit domain-curated primary writers (validated against schema_catalog.json)
# Example: StarSystem = "Location"

[mapped_state_paths]
# Populated as src/ed_state_client/ reducers are implemented; absent entries default to "*unmapped*"
```

---

## 4. Stage-by-Stage Specification

### Stage 1 — `gate.py`
1. Parses root `pyproject.toml` `[tool.uv.sources.ed-models]` `rev` pin (e.g., `v0.2.1` -> `0.2.1`).
2. Loads `data/derived/ed_schema_catalog/schema_catalog.json` and verifies `upstream_versions["ed-models"]` matches the root pin.
3. Loads `data/derived/ed_corpus_miner/empirical_profile.json` and verifies `source_evidence.corpus_cache` is present.
4. Loads and parses `tools/ed-fidelity-matrix/rules/overrides.toml`.
5. Computes SHA-256 fingerprints for all 3 inputs and carries forward `upstream_versions` and `source_evidence` into `ValidatedInputs`.

### Stage 2 — `extractors/foundation_loader.py`
- Extracts `property_writers: dict[str, tuple[CandidateWriterInput, ...]]` from `schema_catalog.json`.
- Extracts `event_stats` (`telemetry.journal` + `Status`) and `snapshot_stats` (`telemetry.snapshot`) from `empirical_profile.json`.
- Maps `StatusTelemetry` -> empirical key `"Status"`, `snapshot_model` -> `snapshot_stats[model_name]` (with alias `ModulesInfo` -> `ModuleInfo` if needed), and `journal_event` -> `event_stats[model_name]`.

### Stage 3 — `resolvers/fidelity_scorer.py`
- Filters out properties in `rules.ignored_properties`.
- Validates every `(prop, model_name)` in `rules.primary_overrides` against `property_writers` (raising `FidelityError` on any invalid property or non-candidate model).
- Computes composite score:
  `score = round(0.30 * s_schema + 0.25 * s_authority + 0.25 * s_presence + 0.20 * s_cadence, 6)`
- Sorts writers by `(-score, not empirical_observed, model_name)`. If a primary override is declared, promotes the overridden writer to index `0` with `override_applied = True`.
- Emits `PropertyRanking(property_name, state_path, primary, fallbacks, candidate_count, observed_writer_count, override_applied)`.

### Stage 4 — `synthesizer.py` (Strictly Pure — `INV-UNI-03`)
- Imports **only** `ed_fidelity_matrix.models` and stdlib (`difflib`, `json`, `pathlib`, `typing`).
- Emits 3 deterministic files:
  1. `data/derived/ed_fidelity_matrix/property_event_matrix.json` (RFC 0002 envelope, `sort_keys=True`, propagated `source_evidence.corpus_cache`).
  2. `docs/reference/derived/canonical_property_map.md` (developer lookup table: property -> primary writer -> fallbacks -> state path).
  3. `docs/reference/derived/ed_fidelity_matrix_review.md` (HITL review report: multi-writer rankings, overrides, unobserved properties, and `*unmapped*` coverage summary).
- Both Markdown files carry `<!-- GENERATED BY \`uv run ed-fidelity-matrix build\` — DO NOT EDIT BY HAND -->`.

---

## 5. Verification Plan

1. `uv sync --all-extras --all-packages` registers `ed-fidelity-matrix` CLI.
2. `uv run ed-fidelity-matrix build` produces all 3 artifacts offline.
3. `uv run ed-fidelity-matrix check` passes byte-for-byte with zero disk writes.
4. `uv run pytest tools/ed-fidelity-matrix/tests/` and `uv run mypy --strict tools/ed-fidelity-matrix/src/` pass cleanly.
5. `uv run python scripts/verify.py` passes all architecture tests + all 3 auto-discovered CLI drift checks (`ed-corpus-mine`, `ed-fidelity-matrix`, `ed-schema-catalog`).
6. All 5 GitHub Actions PR status checks pass on PR #6.
