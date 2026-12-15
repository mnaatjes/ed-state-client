---
title: "SDD 0002: Pipeline 1 — `tools/ed-schema-catalog/` Implementation Design"
tags: ["sdd", "architecture", "ed-schema-catalog", "static-analysis", "ed-models", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0003_ed_schema_catalog_pipeline_architecture.md"
---

# SDD 0002: Pipeline 1 — `tools/ed-schema-catalog/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the exact package layout, immutable IR models, Stage 1–4 modules, output JSON/Markdown schemas, CLI subcommands, and test suite for **Pipeline 1 (`tools/ed-schema-catalog/`)**.

---

## 2. Package Layout (`tools/ed-schema-catalog/`)

```text
tools/ed-schema-catalog/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-schema-catalog` CLI
├── src/
│   └── ed_schema_catalog/
│       ├── __init__.py
│       ├── models.py                    # Immutable IRs: ValidatedInputManifest, FieldInfo, ModelInfo, FlagBitInfo, ExtractedCatalog, ResolvedCatalog
│       ├── gate.py                      # Stage 1: Root pyproject.toml pin == installed ed-models version
│       ├── extractors/
│       │   ├── __init__.py
│       │   └── schema_inspector.py      # Stage 2: Pure dataclass/enum/typing reflection over ed_models
│       ├── resolvers/
│       │   ├── __init__.py
│       │   └── catalog_resolver.py      # Stage 3: Category classification & shared-field candidate writer graph
│       ├── synthesizer.py               # Stage 4: Pure deterministic JSON + Markdown emitter & check byte-differ
│       └── cli.py                       # Stage 0: `uv run ed-schema-catalog build | check | status` (with non-main guard)
└── tests/
    ├── test_gate.py                     # Version lock pass/mismatch tests
    ├── test_inspector_and_resolver.py   # Reflection, nullability, bitmask enums, candidate writer graph
    └── test_synthesizer_and_cli.py      # Byte-for-byte determinism, check drift detection, non-main build guard
```

---

## 3. Stage-by-Stage Specification

### Stage 0 — `cli.py` (`ed-schema-catalog build | check | status`)
- `build [--allow-main]`: Checks active Git branch (refuses to write on `main` unless `--allow-main` is supplied per `INV-UNI-06`), runs Stages 1 -> 2 -> 3 -> 4, writes:
  - `data/derived/ed_schema_catalog/schema_catalog.json`
  - `docs/reference/derived/ed_schema_catalog.md`
- `check`: Runs Stages 1 -> 2 -> 3 -> 4 strictly in memory and compares rendered bytes against the committed JSON and Markdown files. Exits `0` if identical, `1` with unified diff summary if stale or missing.
- `status`: Prints pinned vs. installed `ed-models` version, event/property/flag counts, and whether committed artifacts are in sync.

### Stage 1 — `gate.py`
- Parses root `pyproject.toml` `[tool.uv.sources.ed-models].rev` (stripping leading `v`, e.g., `"v0.2.1"` -> `"0.2.1"`).
- Reads `importlib.metadata.version("ed-models")`.
- Fails fast with `CatalogError` if versions differ.
- Returns `ValidatedInputManifest(ed_models_version="0.2.1")`.

### Stage 2 — `extractors/schema_inspector.py`
- Walks `ed_models` public exports (`dir(ed_models)`) and submodules to discover all public dataclasses (skipping private `_` classes) and `IntFlag` enums (`StatusFlags`, `StatusFlags2`).
- For each dataclass, extracts:
  - `name`, `module`, `bases: tuple[str, ...]`
  - For each `dataclasses.Field`: `name`, `type_str` (canonically normalized), `is_nullable` (`None` in union args or `"None"` in type annotation), `has_default` (`default is not MISSING or default_factory is not MISSING`).
- For `StatusFlags` and `StatusFlags2`, extracts `(bit_index, name, value)` sorted by `bit_index`.

### Stage 3 — `resolvers/catalog_resolver.py`
- Classifies each model into `category`: `"journal_event"`, `"status_telemetry"`, `"snapshot_model"`, or `"domain_submodel"`.
- Builds the canonical **candidate writer graph** (`property_writers: dict[str, tuple[PropertyWriterInfo, ...]]`) mapping every field name (excluding universal envelope fields `timestamp`, `event`) to the sorted list of event/status classes carrying it, along with each class's `type_str`, `is_nullable`, and `has_default`.
- Computes summary counts (`total_models`, `journal_events`, `unique_properties`, `status_flags_bits`, `status_flags2_bits`).

### Stage 4 — `synthesizer.py` (Strictly Pure — `INV-UNI-03`)
- Imports **only** `ed_schema_catalog.models` and stdlib (`json`, `difflib`, `pathlib`).
- Renders `schema_catalog.json` with the RFC 0002 provenance envelope (`schema_version`, `pipeline_name`, `upstream_versions`, `input_fingerprints`, `source_evidence`, `payload`) using `json.dumps(..., indent=2, sort_keys=True) + "\n"`.
- Renders `docs/reference/derived/ed_schema_catalog.md` starting with YAML frontmatter (no wall-clock timestamps!) and `<!-- GENERATED BY uv run ed-schema-catalog build — DO NOT EDIT BY HAND -->`, containing summary counts, `StatusFlags`/`StatusFlags2` bit tables, and top shared properties.

---

## 4. Verification Plan

1. Pin `ed-models` (`v0.2.1`) in root `pyproject.toml` and run `uv sync --all-extras --all-packages`.
2. Run `uv run ed-schema-catalog build` on `feat/ed-schema-catalog` to generate `data/derived/ed_schema_catalog/schema_catalog.json` and `docs/reference/derived/ed_schema_catalog.md`.
3. Run `uv run ed-schema-catalog check` (exits `0`, zero diff).
4. Run `uv run pytest tools/ed-schema-catalog/tests/`.
5. Run `uv run python scripts/verify.py` (passes `pre-commit`, `lint-imports`, `mypy --strict`, all 41+ architecture tests including `INV-UNI-03/04`, `INV-DET-01..05`, `INV-TOP-01/03`, `INV-BND-03` wheel isolation, AND auto-discovered `uv run ed-schema-catalog check`!).
6. Verify all 4 independent GitHub Actions PR status checks pass on PR #4.
