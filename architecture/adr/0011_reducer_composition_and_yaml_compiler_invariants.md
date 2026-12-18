---
title: "ADR-0011: Reducer Composition and YAML Compiler Invariants"
tags: ["adr", "ed-state-client", "invariants", "reducer-compiler", "architecture-tests"]
created_at: "2026-12-18"
last_updated_at: "2026-12-18"
---

# ADR-0011: Reducer Composition and YAML Compiler Invariants

## Status

Accepted

## Context

During implementation of `SystemExplorationState`, ADR-0008 (`ed_reducer_compiler_and_yaml_registry_architecture`) was bypassed by:
1. Placing a hand-authored `reduce_exploration()` function inside `src/ed_state_client/core/domain/exploration.py` instead of compiling from a YAML spec in `rules/*.yaml` into `_generated/reducers/`.
2. Introducing un-derived collection fields (`tuple[str, ...]`, `dict[str, int]`) not backed by 1:1 event properties in `ed-models`.
3. Using `getattr(event, "event", None)` / string-keyed `dict` lookups instead of strongly-typed `isinstance(event, ModelClass)` dispatch.

## Decision

We formalize three enforceable invariants in `tests/architecture/test_reducer_compiler_invariants.py` (executed by `pytest`, `scripts/verify.py`, and pre-commit/CI):

1. **INV-COMP-01 (No Hand-Authored Reducers in `core/domain/`):** `src/ed_state_client/core/domain/` must not define any `reduce_*` function (all reducers must be generated from `rules/*.yaml` into `_generated/reducers/`).
2. **INV-COMP-02 (No Un-derived Mutable/Collection Fields in State Slices):** Reducer state dataclasses must use scalar/optional primitives (`str | None`, `int | None`, `float | None`, `bool`) rather than `dict` or `list` accumulators.
3. **INV-COMP-03 (Strict `isinstance` Event Dispatch):** Reducers must dispatch on `ed-models` types via `isinstance`, never `getattr(event, "event", None)` or raw string-keyed `dict` lookups.
4. **INV-COMP-04 (Generated Reducer Wiring):** Every `*.yaml` reducer spec in `tools/ed-reducer-compiler/rules/reducers/` must have a matching `module_name` field on `GameState` and `slice_name` key in `StateClient.slices`.

## Enforcement Mechanisms

- **Pytest (`tests/architecture/test_reducer_compiler_invariants.py`):** AST-scans `core/domain/*.py` and `_generated/reducers/*.py` on every test run.
- **Verification Script (`scripts/verify.py`) & CI:** Fails the build if any `INV-COMP-*` check fails.
- **Pre-commit:** Runs `ruff` and `pytest` architecture checks before allowing commits to `main`.

## Consequences

- Prevents bypassing `ed_reducer_compiler` by hiding hand-authored reducers in `core/domain/`.
- Guarantees every state slice field maps cleanly to `ed-models` properties and `reducer_audit_worker`.
