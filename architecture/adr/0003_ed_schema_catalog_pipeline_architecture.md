---
title: "ADR 0003: Pipeline 1 — Static Schema & Structural Catalog (`tools/ed-schema-catalog/`)"
status: "Accepted"
tags: ["adr", "architecture", "ed-schema-catalog", "derivation-pipeline", "static-analysis", "rfc-0001", "rfc-0002"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
---

# ADR 0003: Pipeline 1 — Static Schema & Structural Catalog (`tools/ed-schema-catalog/`)

## 1. Context & Problem Statement

In [RFC 0001](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md), `ed-state-client`'s Layer 2 resolution pipelines (`ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`) require an authoritative, version-locked inventory of every event, status model, field, type, nullability constraint, bitmask enum (`StatusFlags`, `StatusFlags2`), and shared-field candidate writer graph defined in upstream `ed-models`.

Inspecting `ed-models` repeatedly inside every downstream pipeline would duplicate reflection logic and risk subtle inconsistencies. This ADR establishes **Pipeline 1 (`tools/ed-schema-catalog/`)** as the sole static schema analyzer in `ed-state-client`, strictly conforming to [RFC 0002](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md) and [ADR 0001](0001_automated_enforcement_of_derivation_and_staging_invariants.md).

---

## 2. RFC 0002 §8 Conformance Declaration

| Checklist Item | Concrete Specification |
| :--- | :--- |
| **1. Workspace Package & CLI** | `tools/ed-schema-catalog/` -> `[project.scripts]` `ed-schema-catalog = "ed_schema_catalog.cli:main"` (`build`, `check`, `status`). |
| **2. Valid Input Manifest** | Class 1 only: Pinned `ed-models` declared in root `pyproject.toml` (`[tool.uv.sources.ed-models]`, currently `rev = "v0.2.1"`) and installed read-only in `.venv`. |
| **3. Stage 1–4 Mapping** | Stage 1 (`gate.py`): Verify root `pyproject.toml` pin == `importlib.metadata.version("ed-models")`.<br>Stage 2 (`extractors/schema_inspector.py`): Pure dataclass/enum/typing reflection over `ed_models` -> immutable `ExtractedCatalog`.<br>Stage 3 (`resolvers/catalog_resolver.py`): Build canonical shared-field candidate writer graphs, classify companion snapshot vs. journal vs. status models, and normalize types -> immutable `ResolvedCatalog`.<br>Stage 4 (`synthesizer.py`): Pure deterministic byte emitter (zero imports from `extractors/` or `resolvers/`, zero timestamps). |
| **4. Standard Output Paths** | Tier-2 JSON: `data/derived/ed_schema_catalog/schema_catalog.json` (RFC 0002 provenance envelope).<br>Tier-2 Markdown: `docs/reference/derived/ed_schema_catalog.md` (with `DO NOT EDIT BY HAND` banner).<br>Tier-3 `_generated/`: *(none)*.<br>Tier-1 `.local/data/`: *(none)*. |
| **5. Human-Verification Trigger** | Fails fast if `ed-models` introduces unparseable type annotations or unrecognized base classes; PR diff on `schema_catalog.json` + `ed_schema_catalog.md` surfaces every added/removed event or field on `ed-models` upgrades. |
| **6. CI Gate Command** | `uv run ed-schema-catalog check` (auto-discovered and executed read-only by `scripts/verify.py` and the `derivation-pipelines` GitHub Actions job). |

---

## 3. Architectural Decisions

### 3.1 Root `ed-models` Pin (`INV-BND-04`)
Root `pyproject.toml` adds `"ed-models"` to `dependencies` and pins its exact release tag in `[tool.uv.sources]`:

```toml
[tool.uv.sources]
ed-models = { git = "https://github.com/mnaatjes/ed-models.git", rev = "v0.2.1" }
```

`tools/ed-schema-catalog/pyproject.toml` depends on `ed-models` (resolved from the root workspace pin) so there is a single source of truth.

### 3.2 Pure Reflection Over `ed_models` (Zero Runtime Side Effects)
Stage 2 inspects `ed_models` dataclasses (`dataclasses.fields`, `typing.get_type_hints` with string fallback) and `IntFlag` enums (`StatusFlags`, `StatusFlags2`) without instantiating runtime clients, reading files, or executing network calls. It extracts:
1. All public event/model classes, their module path, and direct base classes (`JournalEvent`, `StatusTelemetry`, etc.).
2. Every field's name, normalized type string, `is_nullable` (`T | None`), and `has_default` (optionality).
3. Complete `StatusFlags` (32 bits) and `StatusFlags2` (20 bits) bit-position and integer-value maps.
4. Shared-field **candidate writer graph** (mapping every property name -> sorted list of event classes carrying it, with per-event nullability).

### 3.3 Strict Stage 3/4 Separation (`INV-UNI-03`) & Non-`main` Guard (`INV-UNI-06`)
- `models.py` holds all shared immutable IR dataclasses (`ValidatedInputManifest`, `ExtractedCatalog`, `ResolvedCatalog`).
- `synthesizer.py` imports **only** `models.py` and stdlib `json`/`pathlib` (never `extractors/` or `resolvers/`).
- `ed-schema-catalog build` checks the active Git branch and refuses to write on `main` unless `--allow-main` is explicitly passed.

---

## 4. Consequences

### Positive
- Provides the first real Tier-2 foundation JSON artifact (`data/derived/ed_schema_catalog/schema_catalog.json`) consumed offline by Pipelines 3, 4, and 5.
- Activates the real `uv run ed-schema-catalog check` drift gate inside `derivation-pipelines` CI.

### Trade-Offs
- Adding `ed-models` to root `pyproject.toml` pulls `ed-models` into `.venv` and CI sync (required anyway since `ed-state-client` reduces `ed-models` events at runtime).

---

## 5. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [ADR 0001: Automated Enforcement of Derivation Pipeline and Staging Invariants](0001_automated_enforcement_of_derivation_and_staging_invariants.md)
- [SDD 0002: `ed-schema-catalog` Pipeline Implementation Design](../designs/0002_ed_schema_catalog_pipeline_sdd.md)
