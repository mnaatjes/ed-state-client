---
title: "ADR 0013: CI Governance Hardening, Declarative Reducer Compiler, and Telemetry Feedback"
status: "Accepted"
tags: ["adr", "architecture", "ci", "governance", "ed-reducer-compiler", "telemetry", "rfc-0006"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
traceability:
  rfcs:
    - "../rfcs/0006_ci_governance_reducer_compiler_and_telemetry_feedback_loop.md"
  adrs:
    - "0001_automated_enforcement_of_derivation_and_staging_invariants.md"
    - "0008_ed_reducer_compiler_and_yaml_registry_architecture.md"
    - "0011_reducer_composition_and_yaml_compiler_invariants.md"
    - "0012_automatic_slice_change_detection_and_wiring_invariants.md"
---

# ADR 0013: CI Governance Hardening, Declarative Reducer Compiler, and Telemetry Feedback

## 1. Context and Problem Statement

[RFC 0006](../rfcs/0006_ci_governance_reducer_compiler_and_telemetry_feedback_loop.md) identified silent YAML schema drops in `ed-reducer-compiler` (`reset_fields` in `exploration.yaml`), dead `custom_hook` plumbing, missing `CarrierJump` coverage, CI governance gaps against `ci_pipeline_governance.md` (SAST, SCA, coverage floors, `tools/` static analysis), and disconnected empirical variance data in `ed-integration-smoke`.

## 2. Decision Drivers

1. **Zero Silent Spec Drops:** Invalid or unknown YAML keys in `tools/ed-reducer-compiler/rules/reducers/*.yaml` must fail Stage 1 (`gate.py`) immediately.
2. **Strictly Declarative Reducers:** Eliminate ad-hoc Python escape hatches (`custom_hook`) so all compiled reducers are 100% declarative YAML -> generated Python.
3. **Full CI Governance Parity:** Enforce SAST (`bandit`), SCA (`pip-audit`), `--cov` regression floors, JUnit XML/SARIF reporting, and `tools/*/src/` static analysis.
4. **Offline-Safe Telemetry Feedback:** Consume `ed-integration-smoke` `diagnostics.db` strictly via `ed-data-sync` snapshots and `ed-coverage-auditor`.

## 3. Considered Options

1. **Option A — Declarative Hardening + Follow-On CI & Offline Feedback:** Lock `gate.py` with `extra="forbid"`, remove `custom_hook`, add `CarrierJump`, enforce `bandit`/`pip-audit`/`--cov`/JUnit/SARIF in CI, and document all HITL touchpoints in `docs/` (Diátaxis).
2. **Option B — Retain `custom_hook` & Live DB Coupling:** Keep Python hooks in YAML and query `diagnostics.db` directly.

## 4. Decision Outcome

Chosen option: **Option A**.

### Positive Consequences

* Eliminates silent YAML spec bugs (`reset_fields`) at Stage 1.
* Removes `custom_hook` complexity, keeping `ed-reducer-compiler` deterministic and auditable.
* Aligns `.github/workflows/ci.yml` with `ci_pipeline_governance.md` (SAST, SCA, coverage, structured reporting).
* Establishes `ed-coverage-auditor` as the offline-safe bridge for `diagnostics.db` variance data.

### Negative Consequences

* Requires migrating `exploration.yaml` `reset_fields` to `resets:` (`clear_fields`).
* Requires a follow-up CI PR to wire `bandit`, `pip-audit`, and `--cov` thresholds.

## 5. Validation & Touchpoints

* `tools/ed-reducer-compiler/src/ed_reducer_compiler/gate.py` & `rules/reducers/*.yaml`
* `.github/workflows/ci.yml` & `tests/architecture/test_wheel_isolation.py`
* `tools/ed-coverage-auditor/` & `docs/reference/derived/coverage_opportunities.md`
* `docs/` Diátaxis HITL reference documentation (follow-on)
