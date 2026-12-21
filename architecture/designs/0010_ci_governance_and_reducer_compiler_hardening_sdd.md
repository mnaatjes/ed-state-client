---
title: "SDD-010: CI Governance Hardening & Declarative Reducer Compiler"
status: "in-progress"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
related_adrs:
  - "architecture/adr/0013_ci_governance_reducer_compiler_and_telemetry_feedback.md"
related_rfcs:
  - "architecture/rfcs/0006_ci_governance_reducer_compiler_and_telemetry_feedback_loop.md"
---

# SDD-010: CI Governance Hardening & Declarative Reducer Compiler

## 1. Introduction & Skeptic Justification

`ed-reducer-compiler` currently accepts unknown YAML keys silently (causing `reset_fields` in `exploration.yaml` to be dropped), carries dead `custom_hook` plumbing, and lacks `CarrierJump` coverage. Simultaneously, `.github/workflows/ci.yml` omits SAST (`bandit`), SCA (`pip-audit`), `--cov` thresholds, JUnit XML/SARIF reporting, and `tools/*/src/` static analysis. Standard linters (`ruff`, `mypy`) cannot catch semantic YAML schema drift or runtime `ed-models` version skew, justifying targeted hardening in `gate.py`, `ci.yml`, and `tests/`.

## 2. Structural & Dynamic Models

### 2.1 Structural Component Model

```mermaid
flowchart TD
    YAML["rules/reducers/*.yaml"] --> Gate["Stage 1: gate.py (extra=forbid + version lock)"]
    Gate --> SpecVal["Stage 3: spec_validator.py"]
    SpecVal --> Synth["Stage 4: synthesizer.py"]
    Synth --> GenPy["src/ed_state_client/_generated/reducers/*.py"]
    CI[".github/workflows/ci.yml"] --> RuffMypy["ruff + mypy (src/ + tools/*/src/)"]
    CI --> Sec["bandit (SARIF) + pip-audit"]
    CI --> Cov["pytest --cov --junitxml"]
```

### 2.2 Dynamic Validation Flow

```mermaid
sequenceDiagram
    participant Dev as Developer / CI
    participant Gate as gate.py
    participant CI as GitHub Actions
    Dev->>Gate: uv run ed-reducer-compile check
    Gate-->>Dev: Fail fast on unknown YAML keys or version skew
    Dev->>CI: Push / PR
    CI->>CI: ruff + mypy --strict (src/ + tools/*/src/)
    CI->>CI: bandit (SARIF) + pip-audit
    CI->>CI: pytest --cov=ed_state_client --junitxml=reports/junit.xml
```

## 3. Detailed Design

1. **`gate.py` Strictness & `custom_hook` Removal:**
   * Enforce `ALLOWED_TOP_KEYS`, `ALLOWED_FIELD_KEYS`, `ALLOWED_HANDLER_KEYS`, and `ALLOWED_RESET_KEYS`; raise `ReducerCompileError` on any unknown key.
   * Verify `snapshot_hydration_map.json` `upstream_versions.ed-models` matches `pyproject.toml`.
   * Remove `custom_hook` from `gate.py`, `models.py`, and `spec_validator.py`.
2. **YAML Spec Fixes:**
   * Migrate `exploration.yaml` `reset_fields` on `FSDJump` to `resets:` (`clear_fields: [body_count, non_body_count, progress]`).
   * Add `CarrierJump` handlers/resets to `location.yaml` and `exploration.yaml`, then run `uv run ed-reducer-compile build`.
3. **CI Pipeline Hardening (`.github/workflows/ci.yml`):**
   * Expand `ruff check`, `ruff format --check`, and `mypy --strict` to include `tools/*/src/`.
   * Add `bandit -r src/ tools/ -f sarif -o reports/bandit.sarif` and `pip-audit`.
   * Add `--cov=ed_state_client --cov-fail-under=85 --junitxml=reports/junit.xml` to `hexagonal-core`.
4. **HITL Diátaxis Documentation:**
   * Add `docs/reference/hitl_touchpoints.md` cataloging all curated rule files (`tools/*/rules/`).

## 4. Phased PR Sequencing & Verification

### Phase 1: Compiler & Reducer Spec Fixes
* Implement `gate.py` strict key checks, remove `custom_hook`, migrate `exploration.yaml`, add `CarrierJump`, and regenerate `_generated/reducers/`.
* **Verify:** `uv run python scripts/verify.py` + unit tests for `FSDJump` reset and `CarrierJump` projection.

### Phase 2: CI Governance & HITL Docs
* Update `.github/workflows/ci.yml` (`tools/` lint/mypy, `bandit`, `pip-audit`, `--cov`, JUnit XML, SARIF) and add `docs/reference/hitl_touchpoints.md`.
* **Verify:** All 4 CI jobs pass on PR.
