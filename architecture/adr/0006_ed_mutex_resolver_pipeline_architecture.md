---
title: "ADR 0006: Pipeline 4 — Mutual-Exclusivity & Clearing Invariants (`tools/ed-mutex-resolver/`)"
status: "Accepted"
tags: ["adr", "architecture", "ed-mutex-resolver", "derivation-pipeline", "layer-2", "rfc-0001", "rfc-0002"]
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

# ADR 0006: Pipeline 4 — Mutual-Exclusivity & Clearing Invariants (`tools/ed-mutex-resolver/`)

## 1. Context & Problem Statement

*Elite Dangerous* encodes 52+ live telemetry booleans across `StatusFlags` (32 bits) and `StatusFlags2` (20+ bits). Many game states are **mutually exclusive** (for example, a commander cannot be simultaneously `IN_MAIN_SHIP`, `IN_FIGHTER`, and `IN_SRV`, nor simultaneously `DOCKED`, `LANDED`, and `SUPERCRUISE`).

At the same time, developer intuition about *Elite Dangerous* flags is famously error-prone: empirical gameplay mining (ADR 0004) already proved that `FSD_CHARGING` (bit `17`) and `FSD_JUMP` (bit `30`) **co-occurred 18 times** in real telemetry. Hard-coding unverified mutex rules into runtime reducers causes silent state corruption.

This ADR establishes **Pipeline 4 (`tools/ed-mutex-resolver/`)**, a **100% offline Layer 2 Resolution Pipeline** that validates human-curated mutex groups against `schema_catalog.json` and cross-checks every declared pair against real gameplay bit co-occurrence in `empirical_profile.json`.

---

## 2. RFC 0002 §8 Conformance Declaration

| Checklist Item | Concrete Specification |
| :--- | :--- |
| **1. Workspace Package & CLI** | `tools/ed-mutex-resolver/` -> `[project.scripts]` `ed-mutex-resolve = "ed_mutex_resolver.cli:main"` (`build [--allow-main]`, `check`, `status`). |
| **2. Valid Input Manifest** | Class 3 (Frozen Layer 1 JSON): `data/derived/ed_schema_catalog/schema_catalog.json` + `data/derived/ed_corpus_miner/empirical_profile.json`.<br>Class 2 (Declarative Rules): `tools/ed-mutex-resolver/rules/mutex_specs.toml`. |
| **3. Stage 1–4 Mapping** | Stage 1 (`gate.py`): Verify root `pyproject.toml` `ed-models` pin == `schema_catalog.json`, fingerprint both Layer 1 JSONs + `rules/mutex_specs.toml`, and carry over `source_evidence.corpus_cache`.<br>Stage 2 (`extractors/flag_loader.py`): Load `status_flags` / `status_flags2` bit inventories from `schema_catalog.json` and `bit_counts` / `pair_counts` from `empirical_profile.json`.<br>Stage 3 (`resolvers/mutex_resolver.py`): Validate every declared flag name in `rules/mutex_specs.toml` against `ed-models`, **fail-fast** on any empirical contradiction (`cooccurrence_count > 0` for a declared mutex pair), compute bitmasks + peer-clearing maps, discover zero-co-occurrence candidate mutex pairs, and surface unmapped observed bits (e.g., `StatusFlags2` bits `20`, `21`).<br>Stage 4 (`synthesizer.py`): Strictly pure (`INV-UNI-03`) deterministic emitter for `mutex_matrix.json`, `ed_mutex_resolver_review.md`, and Tier-3 `src/ed_state_client/_generated/mutex_groups.py`. |
| **4. Standard Output Paths** | Tier-2 JSON: `data/derived/ed_mutex_resolver/mutex_matrix.json`.<br>Tier-2 Markdown: `docs/reference/derived/ed_mutex_resolver_review.md` (with `DO NOT EDIT BY HAND` banner).<br>Tier-3 `_generated/`: `src/ed_state_client/_generated/mutex_groups.py` (pure stdlib constants, zero `tools/*` imports, `mypy --strict` clean). |
| **5. Human-Verification Trigger** | Never auto-edits `rules/mutex_specs.toml`. Any empirical contradiction fails the gate immediately; zero-co-occurrence pairs and unmapped observed bits are listed in `ed_mutex_resolver_review.md` for deliberate human curation. |
| **6. CI Gate Command** | `uv run ed-mutex-resolve check` (100% offline byte-for-byte verification across all 3 artifacts; auto-discovered by `scripts/verify.py` and CI). |

---

## 3. Architectural Decisions

### 3.1 Fail-Fast Contradiction Gate
If any two flags declared in the same `[groups.<name>]` in `rules/mutex_specs.toml` have `pair_counts["i:j"] > 0` in `empirical_profile.json`, Stage 3 raises `MutexError` detailing the exact group name, flag names, bit indices, and observed co-occurrence count. Contradictory mutex specs can never be synthesized or shipped.

### 3.2 Candidate Mutex Discovery & Unmapped Bit Drift Detection
- **Candidate Pairs:** Any pair of *both-observed* flags (`bit_counts[i] > 0` and `bit_counts[j] > 0`) that was never observed simultaneously (`pair_counts["i:j"] == 0`) and is not already covered by a declared group is emitted in `candidate_pairs` and surfaced in `ed_mutex_resolver_review.md` for human evaluation.
- **Unmapped Observed Bits:** Any bit index present in `empirical_profile.json` `bit_counts` that has no named entry in `schema_catalog.json` (such as `StatusFlags2` bits `20` and `21` in `ed-models v0.2.1`) is explicitly surfaced in `unmapped_observed_bits` as an upstream schema drift signal.

### 3.3 Tier-3 Read-Only Runtime Module (`src/ed_state_client/_generated/mutex_groups.py`)
Pipeline 4 emits a small, strictly typed, zero-dependency Python module (`Final` dicts & `frozenset` bitmasks) under `src/ed_state_client/_generated/mutex_groups.py` so runtime reducers can enforce flag clearing in $O(1)$ without loading JSON files at import time or importing any `tools/*` package (`INV-BND-01`).

---

## 4. Consequences

### Positive
- Runtime state reducers receive pre-validated, empirically audited mutex bitmasks with zero runtime I/O.
- Catches both broken human assumptions (empirical contradictions) and upstream Frontier bit additions (`unmapped_observed_bits`) automatically.

### Trade-Offs
- Candidate pairs discovered from a 20h gameplay snapshot include incidental non-co-occurrences (e.g., flags from playstyles not yet exercised), which is why candidate pairs are strictly HITL-advisory and never auto-promoted into `rules/mutex_specs.toml`.

---

## 5. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [ADR 0003: Pipeline 1 — `ed-schema-catalog`](0003_ed_schema_catalog_pipeline_architecture.md)
- [ADR 0004: Pipeline 2 — `ed-corpus-miner`](0004_ed_corpus_miner_pipeline_architecture.md)
- [SDD 0005: `ed-mutex-resolver` Pipeline Implementation Design](../designs/0005_ed_mutex_resolver_pipeline_sdd.md)
