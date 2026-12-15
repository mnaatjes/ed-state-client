---
title: "SDD 0005: Pipeline 4 — `tools/ed-mutex-resolver/` Implementation Design"
tags: ["sdd", "architecture", "ed-mutex-resolver", "layer-2", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "../rfcs/0001_ed_state_client_deterministic_derivation_architecture.md"
    - "../rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0006_ed_mutex_resolver_pipeline_architecture.md"
---

# SDD 0005: Pipeline 4 — `tools/ed-mutex-resolver/` Implementation Design

## 1. Executive Summary

This Software Design Document (SDD) specifies the package layout, immutable IR models, Stage 1–4 modules, curated `rules/mutex_specs.toml` schema, Tier-2 + Tier-3 output artifacts, and test plan for **Pipeline 4 (`tools/ed-mutex-resolver/`)**.

---

## 2. Package Layout (`tools/ed-mutex-resolver/`)

```text
tools/ed-mutex-resolver/
├── pyproject.toml                       # Dev-only workspace package; registers `ed-mutex-resolve` CLI
├── rules/
│   └── mutex_specs.toml                 # Curated Class-2 mutual-exclusivity group declarations
├── src/
│   └── ed_mutex_resolver/
│       ├── __init__.py
│       ├── models.py                    # Frozen IRs: MutexGroupSpec, ValidatedInputs, FlagBitInfo, ExtractedFlags, ResolvedMutexGroup, CandidateMutexPair, UnmappedObservedBit, ResolvedMutexMatrix
│       ├── gate.py                      # Stage 1: Lock root pyproject ed-models == schema_catalog, fingerprint Layer 1 JSONs + mutex_specs.toml, carry over source_evidence
│       ├── extractors/
│       │   ├── __init__.py
│       │   └── flag_loader.py           # Stage 2: Load StatusFlags/StatusFlags2 bit definitions + empirical bit/pair counts
│       ├── resolvers/
│       │   ├── __init__.py
│       │   └── mutex_resolver.py        # Stage 3: Validate flag names, fail-fast on empirical contradictions, compute clearing masks, discover candidate pairs & unmapped bits
│       ├── synthesizer.py               # Stage 4: Strictly pure JSON + Markdown + _generated/mutex_groups.py emitter & offline check (INV-UNI-03)
│       └── cli.py                       # Stage 0: `uv run ed-mutex-resolve build [--allow-main] | check | status`
└── tests/
    ├── test_gate.py                     # Version lock, fingerprinting, TOML spec validation
    ├── test_resolver.py                 # Contradiction fail-fast, unknown flag rejection, clearing masks, candidate discovery, unmapped bits
    └── test_synthesizer_and_cli.py      # Determinism, _generated/mutex_groups.py import & AST checks, drift detection, INV-UNI-06 branch guard
```

---

## 3. Declarative Rules (`rules/mutex_specs.toml`)

```toml
[groups.vehicle_mode]
bitmask = "StatusFlags"
description = "Commander can only occupy one primary craft at a time."
flags = ["IN_MAIN_SHIP", "IN_FIGHTER", "IN_SRV"]

[groups.flight_station_regime]
bitmask = "StatusFlags"
description = "Docked, landed, and supercruise are mutually exclusive flight regimes."
flags = ["DOCKED", "LANDED", "SUPERCRUISE"]

[groups.fsd_charge_vs_cooldown]
bitmask = "StatusFlags"
description = "FSD cannot charge and cool down simultaneously."
flags = ["FSD_CHARGING", "FSD_COOLDOWN"]

[groups.srv_turret_state]
bitmask = "StatusFlags"
description = "SRV turret cannot be actively used while retracted."
flags = ["SRV_USING_TURRET", "SRV_TURRET_RETRACTED"]

[groups.on_foot_temperature]
bitmask = "StatusFlags2"
description = "Odyssey thermal hazard bands are mutually exclusive."
flags = ["COLD", "HEAT", "VERY_COLD", "VERY_HEAT"]

[groups.multicrew_mode]
bitmask = "StatusFlags2"
description = "Telepresence and physical multicrew are mutually exclusive."
flags = ["TELEPRESENCE_MULTICREW", "PHYSICAL_MULTICREW"]

[groups.on_foot_planet_vs_station]
bitmask = "StatusFlags2"
description = "Commander on foot cannot simultaneously be on a planet and in a station."
flags = ["ON_FOOT_IN_STATION", "ON_FOOT_ON_PLANET"]

[groups.on_foot_hangar_vs_social]
bitmask = "StatusFlags2"
description = "Commander on foot cannot simultaneously be in hangar and social space."
flags = ["ON_FOOT_IN_HANGAR", "ON_FOOT_SOCIAL_SPACE"]
```

---

## 4. Stage-by-Stage Specification

### Stage 1 — `gate.py`
1. Verifies root `pyproject.toml` `ed-models` pin == `schema_catalog.json` `upstream_versions["ed-models"]`.
2. Loads `empirical_profile.json` and verifies `source_evidence.corpus_cache` is present.
3. Parses `tools/ed-mutex-resolver/rules/mutex_specs.toml`, enforcing `bitmask in {"StatusFlags", "StatusFlags2"}` and `len(flags) >= 2` with unique flag names per group.
4. Fingerprints all 3 inputs and propagates `source_evidence`.

### Stage 2 — `extractors/flag_loader.py`
- Parses `status_flags` (32 bits) and `status_flags2` (20 bits) from `schema_catalog.json`.
- Parses `status_flags_cooccurrence` and `status_flags2_cooccurrence` (`bit_counts`, `pair_counts`) from `empirical_profile.json`.

### Stage 3 — `resolvers/mutex_resolver.py`
1. Validates every flag name in every group exists in the declared bitmask (`StatusFlags` or `StatusFlags2`).
2. For every unordered pair `(a, b)` inside each declared group, checks `pair_counts[f"{min_bit}:{max_bit}"]`:
   - If `> 0`, raises `MutexError` immediately (fail-fast empirical contradiction).
3. Computes for each group: `group_mask` (bitwise OR of all member values) and `clear_masks` (`{flag_name: group_mask ^ flag_value}` — the exact bits to clear when `flag_name` becomes active).
4. Scans all observed pairs `(i, j)` (`bit_counts[i] > 0` and `bit_counts[j] > 0`, `i < j`) where `pair_counts[f"{i}:{j}"] == 0` and `(i, j)` is not already covered by a declared group -> emits `candidate_pairs`.
5. Scans `bit_counts` for any bit index not defined in `schema_catalog.json` -> emits `unmapped_observed_bits`.

### Stage 4 — `synthesizer.py` (Strictly Pure — `INV-UNI-03`)
- Imports **only** `ed_mutex_resolver.models` and stdlib (`difflib`, `json`, `pathlib`, `typing`).
- Emits 3 deterministic artifacts:
  1. `data/derived/ed_mutex_resolver/mutex_matrix.json` (RFC 0002 envelope, `sort_keys=True`, propagated `source_evidence.corpus_cache`).
  2. `docs/reference/derived/ed_mutex_resolver_review.md` (with `DO NOT EDIT BY HAND` banner).
  3. `src/ed_state_client/_generated/mutex_groups.py` (and `__init__.py` if absent) containing pure stdlib `Final` constants (`STATUS_FLAGS_MUTEX_GROUPS`, `STATUS_FLAGS2_MUTEX_GROUPS`, `STATUS_FLAGS_CLEAR_MASKS`, `STATUS_FLAGS2_CLEAR_MASKS`), `ruff`-formatted and `mypy --strict` clean.

---

## 5. Verification Plan

1. `uv sync --all-extras --all-packages` installs `ed-mutex-resolve` CLI.
2. `uv run ed-mutex-resolve build` emits all 3 artifacts offline.
3. `uv run ed-mutex-resolve check` passes byte-for-byte with zero disk writes.
4. `uv run pytest tools/ed-mutex-resolver/tests/` and `uv run mypy --strict tools/ed-mutex-resolver/src/ src/` pass cleanly.
5. `uv run python scripts/verify.py` passes all 41+ architecture tests (`INV-BND-01`, `INV-DET-01..05`, `INV-UNI-03/04/06`, `INV-TOP-01..03`) + all 4 auto-discovered CLI drift checks.
6. All 5 GitHub Actions PR status checks pass on PR #7.
