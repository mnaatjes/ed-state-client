---
title: "ADR 0004: Pipeline 2 — Empirical Gameplay Profiler (`tools/ed-corpus-miner/`)"
status: "Accepted"
tags: ["adr", "architecture", "ed-corpus-miner", "derivation-pipeline", "empirical", "rfc-0001", "rfc-0002", "rfc-0003"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "0002_ed_data_sync_staging_controller_architecture.md"
---

# ADR 0004: Pipeline 2 — Empirical Gameplay Profiler (`tools/ed-corpus-miner/`)

## 1. Context & Problem Statement

Static reflection over `ed-models` ([ADR 0003](0003_ed_schema_catalog_pipeline_architecture.md)) reveals *data shapes*, not *gameplay behavior*. Downstream Layer 2 pipelines (`ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`) require real-world empirical statistics:

1. **Event cadence & field presence rates** — to rank primary vs. fallback writer events (`ed-fidelity-matrix`).
2. **Pairwise `StatusFlags` / `StatusFlags2` co-occurrence** — to audit curated mutex groups and flag contradictions (`ed-mutex-resolver`).
3. **Event chronology & journal-to-snapshot trigger pairs** — to validate companion-snapshot hydration and lifecycle reset rules (`ed-hydration-mapper`).

At the same time, raw SQLite gameplay databases (`.local/data/snapshots/corpus_cache/*.db`) are large, binary, personal, and gitignored — CI runners never have access to them.

This ADR establishes **Pipeline 2 (`tools/ed-corpus-miner/`)**, which mines registered immutable snapshots staged by `ed-data-sync` into a compact, anonymized, version-stamped JSON profile (`data/derived/ed_corpus_miner/empirical_profile.json`) that CI and Layer 2 pipelines consume 100% offline.

---

## 2. RFC 0002 §8 Conformance Declaration

| Checklist Item | Concrete Specification |
| :--- | :--- |
| **1. Workspace Package & CLI** | `tools/ed-corpus-miner/` -> `[project.scripts]` `ed-corpus-mine = "ed_corpus_miner.cli:main"` (`build [--snapshot <id>] [--allow-main]`, `check`, `status`). |
| **2. Valid Input Manifest** | Class 4 (local `build` only): Registered immutable `corpus_cache` snapshot from `.local/data/manifest.json` (staged by `ed-data-sync`, opened read-only `file:<path>?mode=ro`).<br>Class 2: `tools/ed-corpus-miner/rules/miner_config.toml` (version filter & excluded control-plane topics). |
| **3. Stage 1–4 Mapping** | Stage 1 (`gate.py`): Verify snapshot `sha256` against `.local/data/manifest.json`, extract **only** the 9 deterministic RFC 0003 §4.1 evidence fields (stripping local-only `origin_uri`, `pulled_at_utc`, `relative_path`, `size_bytes`, `etag`), and hash `rules/miner_config.toml`.<br>Stage 2 (`extractors/corpus_reader.py`): Pure read-only SQLite scan of `raw_telemetry_events` (unhydrated raw `payload_json`), filtering control-plane topics and malformed JSON without retaining raw payloads or commander identifiers.<br>Stage 3 (`resolvers/profile_resolver.py`): Compute event cadence, median inter-arrival times, non-null field presence rates, adjacent chronology transition pairs, journal-to-snapshot trigger pairs, and `StatusFlags`/`StatusFlags2` bit co-occurrence matrices.<br>Stage 4 (`synthesizer.py`): Strictly pure (`INV-UNI-03`) deterministic JSON + Markdown emitter & offline/local `check` verifier. |
| **4. Standard Output Paths** | Tier-2 JSON: `data/derived/ed_corpus_miner/empirical_profile.json`.<br>Tier-2 Markdown: `docs/reference/derived/ed_corpus_miner_summary.md` (with `DO NOT EDIT BY HAND` banner).<br>Tier-3 `_generated/`: *(none)*. |
| **5. Human-Verification Trigger** | PR diff on `empirical_profile.json` + `ed_corpus_miner_summary.md` surfaces new event types, malformed row counts, and sample size growth before Layer 2 pipelines consume the updated profile. |
| **6. CI Gate Command** | `uv run ed-corpus-mine check` (100% offline in CI: validates committed `empirical_profile.json` envelope/provenance and verifies `ed_corpus_miner_summary.md` matches the deterministic Markdown rendered from it; when the exact referenced snapshot exists locally, also re-mines in memory for byte-for-byte verification). |

---

## 3. Architectural Decisions

### 3.1 Raw JSON Mining (Zero Pre-Hydration Bias)
`ed-corpus-miner` reads raw `payload_json` directly via stdlib `sqlite3` + `json.loads` rather than pre-hydrating through `ed-event-client` or `ed-models`. This guarantees:
- Zero dependency on `ed-event-client`, `ed-client-core`, or `ed-models`.
- True empirical field presence rates (unmasked by Python dataclass defaults).
- Immunity to `ed-models` schema refactors.

### 3.2 Dual-Mode `check` Gate (Offline CI + Local Re-Mine)
Because `.local/data/` is gitignored and absent on GitHub Actions runners:
- **Offline CI Mode (no local snapshot present):** `ed-corpus-mine check` parses committed `data/derived/ed_corpus_miner/empirical_profile.json`, verifies its canonical `sort_keys=True` formatting, required RFC 0002 envelope keys, `source_evidence.corpus_cache` fields, zero forbidden local-only keys, and asserts `docs/reference/derived/ed_corpus_miner_summary.md` matches the Markdown re-rendered purely from `empirical_profile.json`.
- **Local Full-Verification Mode (matching `snapshot_id` present in `.local/data/manifest.json`):** Re-runs Stages 1–4 in memory against that exact snapshot and verifies byte-for-byte identity against both committed files.

### 3.3 Strict Anonymization & Determinism (`INV-DET-01..03`)
- Zero raw payloads, commander names, ship names, system names, or credit values are ever emitted — only aggregate event counts, field-key presence rates, transition pairs, and bitmask co-occurrence counts.
- All floats are deterministically rounded (`6` decimals for rates/cadence, `3` decimals for intervals) to prevent cross-platform float drift (`RISK-07`).

---

## 4. Consequences

### Positive
- Completes Layer 1 Foundation Pipelines (`ed-schema-catalog` + `ed-corpus-miner`), unlocking all three Layer 2 resolution pipelines (`ed-fidelity-matrix`, `ed-mutex-resolver`, `ed-hydration-mapper`).
- Proves end-to-end RFC 0003 -> RFC 0002 metadata evidence carry-over (`source_evidence.corpus_cache`) with zero local host-path leakage.

### Trade-Offs
- Initial empirical profile reflects the current 3,271-row snapshot (`RISK-01`), which naturally grows richer as additional gameplay sessions are pulled via `ed-data-sync pull` and re-mined via `ed-corpus-mine build`.

---

## 5. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [RFC 0003: Staging & Snapshot Acquisition Controller (`ed-data-sync`)](../rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md)
- [SDD 0003: `ed-corpus-miner` Pipeline Implementation Design](../designs/0003_ed_corpus_miner_pipeline_sdd.md)
