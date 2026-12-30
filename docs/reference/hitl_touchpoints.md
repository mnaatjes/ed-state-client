---
title: "Human-in-the-Loop (HITL) Touchpoints Reference"
tags: ["reference", "hitl", "governance", "rules", "derivation-pipeline"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
---

# Human-in-the-Loop (HITL) Touchpoints Reference

All semantic decisions in `ed-state-client` are isolated to schema-validated, version-controlled rule files. Pipelines never auto-mutate these files (`INV-DET-06`).

| Pipeline | Curated Rule File(s) | Purpose |
| :--- | :--- | :--- |
| `ed-data-sync` | `tools/ed-data-sync/sources.toml` | Registers offline snapshot sources and adapters. |
| `ed-corpus-miner` | `tools/ed-corpus-miner/rules/miner_config.toml` | Configures corpus mining filters and thresholds. |
| `ed-fidelity-matrix` | `tools/ed-fidelity-matrix/rules/overrides.toml` | Curates property-to-event fidelity overrides. |
| `ed-mutex-resolver` | `tools/ed-mutex-resolver/rules/mutex_specs.toml` | Defines mutually exclusive state flag groups. |
| `ed-hydration-mapper` | `tools/ed-hydration-mapper/rules/hydration_rules.toml` | Maps startup/snapshot hydration triggers and resets. |
| `ed-reducer-compiler` | `tools/ed-reducer-compiler/rules/reducers/*.yaml` | Declares state slice fields, event handlers, and resets. |

## Adding a New State Slice Checklist

1. Declare `tools/ed-reducer-compiler/rules/reducers/<slice>.yaml` and compile to `_generated/reducers/<slice>.py`.
2. Add the slice field to `GameState` in `src/ed_state_client/core/domain/game_state.py`.
3. Expose the slice property and `slices` entry on `EdStateClient` in `src/ed_state_client/adapters/driving/state_client.py`.
4. Export the new slice class in `src/ed_state_client/__init__.py` (`__all__`), enforced by `tests/architecture/test_facade_invariants.py`.
