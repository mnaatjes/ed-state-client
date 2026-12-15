---
title: "ADR 0005: Pipeline 3 — Property-to-Event Fidelity Matrix (`tools/ed-fidelity-matrix/`)"
status: "Proposed"
tags: ["adr", "architecture", "ed-fidelity-matrix", "derivation-pipeline", "layer-2", "rfc-0001", "rfc-0002"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "0003_ed_schema_catalog_pipeline_architecture.md"
    - "0004_ed_corpus_miner_pipeline_architecture.md"
---

# ADR 0005: Pipeline 3 — Property-to-Event Fidelity Matrix (`tools/ed-fidelity-matrix/`)

## 1. Context & Problem Statement

In *Elite Dangerous* telemetry, `242` out of `558` domain properties are written by **multiple** event or snapshot models (for example, `StarSystem`, `FuelMain`, `BodyName`, `MarketID`, and `StationName`). Without a deterministic ranking of which event is the **primary** source of truth versus a **fallback** source, hand-written state reducers risk silent overwrites, stale data, and inconsistent state projections.

Layer 1 Foundation Pipelines now provide both frozen inputs required to solve this offline:

1. [`data/derived/ed_schema_catalog/schema_catalog.json`](../../data/derived/ed_schema_catalog/schema_catalog.json) (ADR 0003): Every candidate writer model per property, its category (`status_telemetry`, `snapshot_model`, `journal_event`), nullability, and default status.
2. [`data/derived/ed_corpus_miner/empirical_profile.json`](../../data/derived/ed_corpus_miner/empirical_profile.json) (ADR 0004): Observed event cadence, non-null field presence rates, and separated `snapshot_stats` vs. `event_stats`.

This ADR establishes **Pipeline 3 (`tools/ed-fidelity-matrix/`)**, the first **Layer 2 Resolution Pipeline** — running **100% offline** in both local development and GitHub Actions CI with zero access to `.local/data/` or `ed-models` runtime reflection.

---

## 2. RFC 0002 §8 Conformance Declaration

| Checklist Item | Concrete Specification |
| :--- | :--- |
| **1. Workspace Package & CLI** | `tools/ed-fidelity-matrix/` -> `[project.scripts]` `ed-fidelity-matrix = "ed_fidelity_matrix.cli:main"` (`build [--allow-main]`, `check`, `status`). |
| **2. Valid Input Manifest** | Class 3 (Frozen Layer 1 JSON): `data/derived/ed_schema_catalog/schema_catalog.json` + `data/derived/ed_corpus_miner/empirical_profile.json`.<br>Class 2 (Declarative Rules): `tools/ed-fidelity-matrix/rules/overrides.toml`. |
| **3. Stage 1–4 Mapping** | Stage 1 (`gate.py`): Verify `schema_catalog.json` matches pinned `ed-models` in root `pyproject.toml`, fingerprint both Layer 1 JSON files and `rules/overrides.toml`, and carry over `source_evidence.corpus_cache` from `empirical_profile.json`.<br>Stage 2 (`extractors/foundation_loader.py`): Parse `property_writers`, `event_stats`, and `snapshot_stats` into frozen IRs (zero imports of `ed-models` or sibling `tools/*`).<br>Stage 3 (`resolvers/fidelity_scorer.py`): Score and deterministically rank candidate writers per property into `primary` and `fallbacks`, validate `[primary_overrides]`, filter `[ignored_properties]`, and tag `*unmapped*` properties.<br>Stage 4 (`synthesizer.py`): Strictly pure (`INV-UNI-03`) deterministic emitter for JSON + dual Markdown reports and byte-for-byte offline `check`. |
| **4. Standard Output Paths** | Tier-2 JSON: `data/derived/ed_fidelity_matrix/property_event_matrix.json`.<br>Tier-2 Markdown: `docs/reference/derived/canonical_property_map.md` and `docs/reference/derived/ed_fidelity_matrix_review.md` (both with `DO NOT EDIT BY HAND` banners).<br>Tier-3 `_generated/`: *(none)*. |
| **5. Human-Verification Trigger** | PR diff on `ed_fidelity_matrix_review.md` highlights multi-writer rankings, unobserved-only properties, override applications, and `*unmapped*` reducer coverage gaps. |
| **6. CI Gate Command** | `uv run ed-fidelity-matrix check` (100% offline byte-for-byte re-derivation in CI; auto-discovered by `scripts/verify.py` and `.github/workflows/ci.yml`). |

---

## 3. Architectural Decisions

### 3.1 Composite Deterministic Fidelity Scoring
Each candidate writer `w` for property `p` receives a deterministic composite score in `[0.0, 1.0]`:

$$S_{\text{fidelity}}(p, w) = \text{round}(0.30 \cdot S_{\text{schema}} + 0.25 \cdot S_{\text{authority}} + 0.25 \cdot S_{\text{presence}} + 0.20 \cdot S_{\text{cadence}}, 6)$$

- **`S_schema` (`0.30`):** `1.0` if required (`not is_nullable and not has_default`), `0.70` if non-nullable with default, `0.35` if nullable (`T | None`).
- **`S_authority` (`0.25`):** `1.0` for `status_telemetry` (`StatusTelemetry`), `0.85` for `snapshot_model`, `0.70` for `journal_event`.
- **`S_presence` (`0.25`):** Exact empirical `field_presence_rates[p]` when the writer was observed (`count > 0`); neutral prior `0.50` when unobserved (`count == 0`, flagged `empirical_observed: false`) so valid but rare events do not collapse to `0.00`.
- **`S_cadence` (`0.20`):** Normalized log-cadence $\min(1.0, \ln(1 + \lambda) / \ln(1 + 60.0))$ (`0.0` when unobserved).
- **Deterministic Tie-Breaker:** Descending `score`, then `empirical_observed` (`True` before `False`), then ascending `model_name`.

### 3.2 Fail-Fast Override Validation & Unmapped Tracking
- Every entry in `rules/overrides.toml` `[primary_overrides]` is strictly validated in Stage 3: if an override references an unknown property or a model that is not a schema-valid candidate writer for that property, the pipeline fails immediately with a descriptive error.
- Properties not yet listed in `[mapped_state_paths]` receive `state_path = "*unmapped*"`, creating a live, auditable backlog for future runtime reducer implementation.

### 3.3 Full Lineage Carry-Over (RFC 0003 §4.2)
`property_event_matrix.json` carries forward:
- `upstream_versions`: `"ed-models"` (from `schema_catalog.json`) and `"telemetry_producer"` (from `empirical_profile.json`).
- `input_fingerprints`: SHA-256 digests of `schema_catalog.json`, `empirical_profile.json`, and `tools/ed-fidelity-matrix/rules/overrides.toml`.
- `source_evidence`: Exact 9-field `corpus_cache` evidence block propagated verbatim from `empirical_profile.json`.

---

## 4. Consequences

### Positive
- Provides the authoritative property-to-event ranking needed to design `src/ed_state_client/` reducers without guesswork.
- Runs 100% offline in CI with full byte-for-byte drift detection (`INV-DET-01`).

### Trade-Offs
- Properties whose writers have not yet appeared in `empirical_profile.json` rely on the neutral `0.50` presence prior until richer gameplay snapshots are mined via `ed-corpus-mine build`.

---

## 5. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [ADR 0003: Pipeline 1 — `ed-schema-catalog`](0003_ed_schema_catalog_pipeline_architecture.md)
- [ADR 0004: Pipeline 2 — `ed-corpus-miner`](0004_ed_corpus_miner_pipeline_architecture.md)
- [SDD 0004: `ed-fidelity-matrix` Pipeline Implementation Design](../designs/0004_ed_fidelity_matrix_pipeline_sdd.md)
