---
title: "RFC 0006: CI Governance Hardening, Reducer Compiler Fixes, and Telemetry Feedback Loop"
tags: ["rfc", "architecture", "ci", "governance", "ed-reducer-compiler", "telemetry", "invariants"]
created_at: "2026-12-20"
last_updated_at: "2026-12-21"
status: "accepted"
traceability:
  rfcs:
    - "0001_ed_state_client_deterministic_derivation_architecture.md"
    - "0002_canonical_deterministic_derivation_pipeline_blueprint.md"
    - "0005_reducer_authoring_recipe_and_shape_selection_protocol.md"
  adrs:
    - "../adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "../adr/0008_ed_reducer_compiler_and_yaml_registry_architecture.md"
    - "../adr/0011_reducer_composition_and_yaml_compiler_invariants.md"
    - "../adr/0012_automatic_slice_change_detection_and_wiring_invariants.md"
---

# RFC 0006: CI Governance Hardening, Reducer Compiler Fixes, and Telemetry Feedback Loop

## 1. Context & Problem Statement

A cross-repository audit of `ed-state-client` against `.gemini/rules/ci_pipeline_governance.md` and empirical runtime telemetry from `ed-integration-smoke` (`.local/db/diagnostics.db`) identified three categories of structural risk:

1. **Silent Reducer Compiler & YAML Spec Bugs (`tools/ed-reducer-compiler/`):**
   * `exploration.yaml` declares `reset_fields` on `FSDJump`, but `gate.py` only parses `field_map` and `set_literals` on `handlers` and performs no strict unknown-key validation. As a result, `body_count`, `non_body_count`, and `progress` are never cleared on jump.
   * `custom_hook` is parsed in `gate.py` and carried into `ResolvedReducer` by `spec_validator.py`, but `synthesizer.py` never emits or wires it.
   * `CarrierJump` is missing from `location.yaml` and `exploration.yaml`.

2. **CI Governance Gaps (`.github/workflows/ci.yml` & `tests/architecture/`):**
   * No SAST (`bandit`) or SCA (`pip-audit`) gates exist in CI or pre-commit.
   * `pytest-cov` is declared in `pyproject.toml`, but CI runs `pytest` without `--cov` thresholds, JUnit XML, or SARIF reporting.
   * `ruff` and `mypy --strict` in `ci.yml` target `src/` and `tests/architecture/`, skipping `tools/*/src/`.
   * `gate.py` checks `ed-models` version lock on `schema_catalog.json`, but not on `snapshot_hydration_map.json`.
   * `ed_reducer_compiler/` is omitted from `FORBIDDEN_WHEEL_PREFIXES` in `tests/architecture/test_wheel_isolation.py`.

3. **Unconnected Empirical Telemetry (`ed-integration-smoke`):**
   * `diagnostics.db` contains `42,965` `reducer_variances` rows, `11,154,000` `event_latencies` rows (avg `13.87 ms`, max `802.03 ms`), and `930,999` `event_relationships` rows.
   * `Scan` (`0.2.3`) triggers `1,502` `unmapped_key_match` variances each for `LocationState` (`star_system`, `body_id`, `system_address`) and `SystemExplorationState` (`star_system`).
   * `reducer_audit_worker.py` passes raw `dict` payloads to `client.apply(payload)` instead of hydrated `ed_models` instances, causing `isinstance(...)` checks to silently no-op (`reducer_value = None`).

---

## 2. Decision Drivers

1. **Zero Silent Spec Drops:** Invalid or unknown keys in `tools/ed-reducer-compiler/rules/reducers/*.yaml` must fail Stage 1 (`gate.py`) immediately.
2. **Full CI Governance Parity:** Every gate category in `ci_pipeline_governance.md` (SAST, SCA, coverage, structured reporting, `tools/` static analysis) must be explicitly configured as blocking or advisory.
3. **Closed-Loop Empirical Validation:** `ed-integration-smoke` variance and co-occurrence data must inform `ed-reducer-compiler` specs and `ed-fidelity-matrix` / `ed-mutex-resolver` rules without coupling runtime code to `ed-integration-smoke`.

---

## 3. Considered Options

| Option | Summary | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **Option A: Targeted Compiler & CI Hardening + Offline Feedback** | Fix `gate.py` strictness, add `CarrierJump`, close CI gaps (`bandit`, `pip-audit`, `--cov`, `tools/` lint/mypy), and export sanitized variance summaries from `ed-integration-smoke` for HITL review. | Preserves Hexagonal & offline CI invariants (`INV-STG-05`, `INV-BND-01`). Zero runtime coupling. | Requires manual/CLI sync of variance reports between repos. |
| **Option B: Live Telemetry Coupling** | Have `ed-state-client` tools query `ed-integration-smoke` `diagnostics.db` directly. | Automated feedback. | Violates `INV-STG-05` and offline CI determinism. |

**Recommended Option:** **Option A** — preserves all offline determinism and boundary invariants while closing every identified bug and CI gap.

---

## 4. Proposed Remediation Plan

### 4.1 `ed-reducer-compiler` & Reducer Specs

1. **Strict YAML Schema Validation (`gate.py`):** Reject unknown keys on top-level, `fields`, `handlers`, and `resets` entries (`extra="forbid"`); migrate `exploration.yaml` `reset_fields` to `resets:` (`clear_fields`).
2. **Remove `custom_hook`:** Remove `custom_hook` from `gate.py`, `models.py`, and `spec_validator.py` to keep `ed-reducer-compiler` strictly declarative.
3. **Add `CarrierJump`:** Add `CarrierJump` handlers/resets to `location.yaml` and `exploration.yaml`.
4. **Type-Safe `apply()` Guard:** Log or raise a clear `DomainValidationError` when `EdStateClient.apply()` receives a raw `dict` instead of a hydrated `ed_models` / `GameProcessEvent` object.
5. **HITL Documentation:** Document all Human-in-the-Loop (HITL) touchpoints in `docs/` (Diátaxis) when implementing the follow-on ADR.

### 4.2 CI Pipeline & Architecture Gates

1. **Expand `ruff` & `mypy --strict`:** Include `tools/*/src/` in `.github/workflows/ci.yml`.
2. **Add SAST & SCA:** Implement `bandit` (SAST) and `pip-audit` (SCA) in `.github/workflows/ci.yml` as a follow-up CI PR.
3. **Coverage & Structured Reporting:** Enable `--cov=ed_state_client` regression floors, `--junitxml=reports/junit.xml`, and SARIF uploads in `hexagonal-core`.
4. **Complete `INV-BND-03` & `INV-DET-04`:** Verify `snapshot_hydration_map.json` `ed-models` version in `gate.py` (and keep `test_wheel_isolation.py` updated for all `tools/*` packages).

### 4.3 `ed-integration-smoke` Telemetry Feedback Loop

1. **Deterministic Coverage Auditor (Implemented):** `tools/ed-coverage-auditor/` (`ed-coverage-audit`) reads staged `diagnostics` snapshots via `ed-data-sync` and emits `data/derived/ed_coverage_auditor/coverage_opportunities.json` and `docs/reference/derived/coverage_opportunities.md`.
2. **Hydrate `reducer_audit_worker.py`:** Tracked in `ed-integration-smoke` RFC 0008 (PR #38) to pass hydrated `ed_models` instances instead of raw `dict`s.
