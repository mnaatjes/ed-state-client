---
title: "SDD-012: Remove ed-rules Dependency and Unwire Rule Observer Hooks"
status: "proposed"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
tags: ["sdd", "ed-state-client", "ed-rules", "ed-probes", "ed-monitor", "cleanup"]
---

# SDD-012: Remove `ed-rules` Dependency and Unwire Rule Observer Hooks

## 1. Context and Scope

An architectural audit of the `ed-*` fleet confirmed that `ed-probes` and `ed-monitor` have **zero** dependencies or code references in `ed-state-client`. However, `ed-state-client` currently depends on `ed-rules>=0.2.0` solely to evaluate two trivial state-transition predicates (`state_changed` and `sequence_advanced`) when an optional `DecisionObserver` is supplied.

To eliminate brittle cross-repository coupling and simplify `ed-state-client`'s runtime dependency graph (leaving only `ed-models`), this SDD specifies the exact removal procedure for `ed-rules` (and verification that `ed-probes` / `ed-monitor` remain absent).

## 2. Target Inventory

| File | Current Usage | Action |
| :--- | :--- | :--- |
| `pyproject.toml` | Line 9 (`"ed-rules>=0.2.0"`), Line 14 (`[tool.uv.sources]`), Line 76 (`mypy` override) | Remove all three entries |
| `uv.lock` | Pinned `ed-rules` resolution | Regenerate via `uv lock` |
| `src/ed_state_client/core/domain/policies.py` | `StateTransitionContext`, `STATE_CLIENT_RULES` using `RuleTableBuilder` | Delete file |
| `src/ed_state_client/core/use_cases/apply_event.py` | Imports `DecisionObserver`, `evaluate_rules`, `policies`; accepts `observer` kwarg | Remove `ed_rules` imports, `observer` parameter, and evaluation block |
| `src/ed_state_client/adapters/driving/state_client.py` | `EdStateClient.__init__(..., observer=...)` and `apply()` `DecisionObserver` block | Remove `observer` parameter, `self._observer`, and `ed_rules` import/evaluation |
| `tests/unit/test_state_client_rules.py` | Unit tests for `STATE_CLIENT_RULES` and `_FakeObserver` | Delete file |

## 3. Removal Procedure

### Step 1: Update Dependency Manifest

1. Remove `"ed-rules>=0.2.0"` from `[project.dependencies]` in `pyproject.toml`.
2. Remove `ed-rules = { git = "https://github.com/mnaatjes/ed-rules.git", tag = "v0.2.0" }` from `[tool.uv.sources]` in `pyproject.toml`.
3. Remove `"ed_rules"` and `"ed_rules.*"` from `[[tool.mypy.overrides]]` in `pyproject.toml`.

### Step 2: Remove Domain Policy Module

1. Verify no other modules import `ed_state_client.core.domain.policies` (`rg -n "policies" src/ tests/`).
2. Delete `src/ed_state_client/core/domain/policies.py`.

### Step 3: Unwire `ProcessEventUseCase` (`apply_event.py`)

1. Remove `from ed_rules import DecisionObserver, evaluate_rules`.
2. Remove `from ..domain.policies import STATE_CLIENT_RULES, StateTransitionContext`.
3. Remove `*, observer: DecisionObserver | None = None` from `ProcessEventUseCase.__init__()` and `self._observer = observer`.
4. Remove the `if self._observer is not None:` evaluation block in `ProcessEventUseCase.apply_event()`.

### Step 4: Unwire `EdStateClient` (`state_client.py`)

1. Remove `observer: object | None = None` from `EdStateClient.__init__()` and `self._observer = observer`.
2. Remove the `if self._observer is not None:` block (lines 67–77) in `EdStateClient.apply()`, including the lazy `from ed_rules import DecisionObserver, evaluate_rules` and `policies` imports.
3. Preserve `if updated.sequence != prev_seq:` subscriber notification behavior unchanged.

### Step 5: Remove Obsolete Unit Tests & Refresh Lockfile

1. Delete `tests/unit/test_state_client_rules.py`.
2. Check if any container/factory or test fixture passes `observer=` to `ProcessEventUseCase` or `EdStateClient` (`rg -n "observer" src/ tests/`) and remove any remaining call sites.
3. Run `uv lock` and `uv sync` to strip `ed-rules` from the virtual environment.

## 4. Verification Gates

All checks must pass after Step 5 with zero `ed-rules`, `ed-probes`, or `ed-monitor` references remaining in `pyproject.toml`, `src/`, or `tests/`:

```bash
rg -n "ed_rules|ed-rules|ed_probes|ed-probes|ed_monitor|ed-monitor" pyproject.toml src/ tests/
.venv/bin/ruff check .
.venv/bin/mypy src/ tests/
.venv/bin/lint-imports
.venv/bin/pytest
```
