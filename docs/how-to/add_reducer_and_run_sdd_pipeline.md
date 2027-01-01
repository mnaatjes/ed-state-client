---
title: "How to Add a Reducer and Run the Spec-Driven Pipeline CLI"
tags: ["how-to", "sdd", "cli", "reducers", "ed-state-client"]
created_at: "2027-01-01"
last_updated_at: "2027-01-01"
---

# How to Add a Reducer and Run the Spec-Driven Pipeline CLI

This guide explains how to operate the 8 Spec-Driven Development (SDD) pipeline CLI tools in `ed-state-client` and how to add a new declarative state reducer.

---

## Prerequisites

1. Check out a feature branch (`build` commands refuse to run on `main` unless `--allow-main` is passed).
2. Sync the `uv` workspace so all `tools/*` CLI entry points are installed:

```bash
uv sync --all-extras --all-packages --locked
```

---

## 1. Pipeline CLI Overview

All 8 workspace CLIs support `-V` / `--version` and `--json` (`RFC 0031`), and all derivation compilers expose `build`, `check` (offline CI drift gate), and `status`:

| Stage | CLI Command | Purpose |
| :--- | :--- | :--- |
| **0. Staging** | `ed-data-sync` (`pull`, `list`, `select`, `verify`, `prune`) | Stage and pin immutable `.local/data/` snapshots. |
| **1. Schema Catalog** | `ed-schema-catalog` (`build`, `check`, `status`) | Catalog pinned `ed-models` schemas into `data/derived/ed_schema_catalog/`. |
| **2. Corpus Miner** | `ed-corpus-mine` (`build`, `check`, `status`) | Profile staged gameplay logs into `data/derived/ed_corpus_miner/`. |
| **3a. Fidelity Matrix** | `ed-fidelity-matrix` (`build`, `check`, `status`) | Rank property-to-event fidelity into `data/derived/ed_fidelity_matrix/`. |
| **3b. Mutex Resolver** | `ed-mutex-resolve` (`build`, `check`, `status`) | Resolve mutual-exclusivity/bitmask rules into `_generated/mutex_groups.py`. |
| **3c. Hydration Mapper** | `ed-hydration-map` (`build`, `check`, `status`) | Map companion snapshot resets into `data/derived/ed_hydration_mapper/`. |
| **4. Coverage Auditor** | `ed-coverage-audit` (`build`, `check`, `status`) | Report missing reducer coverage opportunities. |
| **5. Reducer Compiler** | `ed-reducer-compile` (`build`, `check`, `status`) | Compile `tools/ed-reducer-compiler/rules/reducers/*.yaml` into `_generated/reducers/`. |

---

## 2. How to Add a New Declarative Reducer

1. **Create a YAML Spec:** Add a new file under `tools/ed-reducer-compiler/rules/reducers/<name>.yaml` (alongside `exploration.yaml`, `location.yaml`, and `ship.yaml`):

```yaml
slice_name: MySliceState
module_name: my_slice
reducer_name: MySliceReducer
description: "Track custom state fields from journal events."
fields:
  - name: example_field
    type: "str | None"
    default: null
handlers:
  - event: FSDJump
    role: transition
    field_map:
      StarSystem: example_field
    set_literals: {}
resets:
  - event: Died
    clear_fields:
      - example_field
    set_literals: {}
```

2. **Compile the Reducer:** Run `ed-reducer-compile build` to emit the reducer module under `src/ed_state_client/_generated/reducers/` and update `docs/reference/derived/compiled_reducers.md`:

```bash
uv run ed-reducer-compile build
```

3. **Verify Zero Drift and Orphan Fields:**

```bash
uv run ed-reducer-compile check
```

4. **Extend Imperative Logic (If Needed):** Never edit files inside `src/ed_state_client/_generated/` by hand. If your reducer needs custom logic beyond `field_map`, `set_literals`, and `clear_fields`, wrap or compose it in `src/ed_state_client/core/`.

---

## 3. Full Pipeline Verification

Run the full repository verification suite (pre-commit, `lint-imports`, `mypy`, `pytest`, and all 7 offline `check` drift gates):

```bash
uv run python scripts/verify.py
```
