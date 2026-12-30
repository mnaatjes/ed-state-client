# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.1] - 2026-12-30

## [0.7.1] - 2026-12-30

### Added
- Aligned Agent & LLM context (`GEMINI.md`, `AGENTS.md`, `.agents/skills/verify-all/SKILL.md`, and `run-state-client-tools/SKILL.md`) per `RFC 0032` (`#29`, `#30`).

## [0.7.0] - 2026-12-30

### Added

- Exported `SystemExplorationState` in `ed_state_client.__all__` (`FAC-04`, `#28`).
- Added `tests/architecture/test_facade_invariants.py` (`FAC-01`, dynamic `FAC-04` across `EdStateClient.slices`, `FAC-10`, `#28`).
- Added 4-step slice wiring checklist to `docs/reference/hitl_touchpoints.md` (`#28`).

### Changed

- Bumped `ed-models` dependency to `v0.2.2` and rebuilt derivation pipeline artifacts (`#28`).

### Removed

- Deleted unused `src/ed_state_client/adapters/driving/cli_health.py` stub and `Container.build_cli_health_adapter()` (`FAC-10`, `#28`).

## [0.6.0] - 2026-12-29

### Removed

- Authored [SDD 012](architecture/designs/0012_remove_ed_rules_dependency_sdd.md) and removed `ed-rules` dependency from `pyproject.toml`, `uv.lock`, and mypy overrides (`#26`, `#27`).
- Deleted `src/ed_state_client/core/domain/policies.py` and `tests/unit/test_state_client_rules.py`, and unwired `DecisionObserver` / `evaluate_rules` hooks from `ProcessEventUseCase` and `EdStateClient` (`#27`).

## [0.4.0] - 2026-12-21

### Added

- Authored [RFC 0007](architecture/rfcs/0007_production_consumer_contract_and_strict_event_typing.md), [ADR 0014](architecture/adr/0014_production_consumer_contract_and_strict_event_typing.md), and [SDD 011](architecture/designs/0011_production_consumer_contract_and_strict_event_typing_sdd.md) defining the production consumer contract and strict event typing (`#24`).
- Enforced `DomainValidationError` in `ProcessEventUseCase.apply_event()` when raw `dict`, `str`, `bytes`, or `list` inputs are passed instead of hydrated `ed_models` / `GameProcessEvent` instances (`#24`).
- Added Diátaxis consumer contract reference (`docs/reference/consumer_contract.md`) and `ed-event-client` integration guide (`docs/how-to/integrate_ed_event_client.md`) (`#24`).

## [0.3.0] - 2026-12-21

### Added

- Authored [RFC 0006](architecture/rfcs/0006_ci_governance_reducer_compiler_and_telemetry_feedback_loop.md), [ADR 0013](architecture/adr/0013_ci_governance_reducer_compiler_and_telemetry_feedback.md), and [SDD 010](architecture/designs/0010_ci_governance_and_reducer_compiler_hardening_sdd.md) for CI governance hardening, declarative reducer compiler, and telemetry feedback (`#22`, `#23`).
- Implemented `tools/ed-coverage-auditor/` (`ed-coverage-audit` CLI) generating `coverage_opportunities.json` and `docs/reference/derived/coverage_opportunities.md` from staged `diagnostics` snapshots (`#22`).
- Added `docs/reference/hitl_touchpoints.md` cataloging all curated HITL rule files (`#23`).
- Expanded `.github/workflows/ci.yml` with `tools/*/src/` `ruff` + `mypy --strict`, `--cov=ed_state_client`, `--junitxml=reports/junit.xml`, `bandit` (SARIF), and `pip-audit` (`#23`).

### Fixed

- Enforced strict YAML key allowlists and `snapshot_hydration_map.json` version lock in `ed-reducer-compiler` `gate.py`, and removed dead `custom_hook` plumbing (`#23`).
- Migrated `exploration.yaml` `reset_fields` to `resets:` (`clear_fields`) and added `CarrierJump` to `location.yaml` and `exploration.yaml` (`#23`).
- Synced `uv.lock` with `pyproject.toml` and enforced `uv sync --locked` in CI (`#21`).

## [0.1.2] - 2026-12-17

### Fixed

- Added `SupercruiseExit` and `ApproachBody` transition writers for `body` and `body_id` in `location.yaml` and recompiled `LocationReducer` (`#14`).

## [0.1.1] - 2026-12-17

### Added

- Added immutable `GameProcessSlice` (`state`, `is_running`, `pid`, `process_name`, `exit_reason`) to `GameState`, structural `GameProcessEvent` reduction in `reduce_game_state()`, and top-level `GameProcessSlice` export ([ADR 0010](architecture/adr/0010_game_process_lifecycle_state_slice.md), [SDD 0009](architecture/designs/0009_game_process_state_slice_design.md), `#12`).

## [0.1.0] - 2026-12-16

### Added

- [Conversation UUID: `1b7bde21-2f19-4ccc-b45f-5b6f1a7166e5`]
- Scaffolded `ed-state-client` from `python-hexagonal-template` (`v0.1.6`) with UP Governance Core (`architecture/`), Diátaxis (`docs/`), Tier-2 derived root (`data/derived/`), workspace tooling root (`tools/`), and gitignored local staging (`.local/`).
- Migrated and renumbered foundational RFCs ([RFC 0001](architecture/rfcs/0001_ed_state_client_deterministic_derivation_architecture.md), [RFC 0002](architecture/rfcs/0002_canonical_deterministic_derivation_pipeline_blueprint.md), [RFC 0003](architecture/rfcs/0003_staging_snapshot_acquisition_and_manifest_controller.md)).
- Authored [ADR 0001](architecture/adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md) and Boehm-UP [Risk Register](architecture/risk/risk-list.md), implementing 5-layer automated enforcement: pre-commit hooks (`.pre-commit-config.yaml`), 6 `import-linter` boundary contracts (`.importlinter`), wheel isolation (`pyproject.toml`), 41 architectural compliance tests (`tests/architecture/`), auto-discovering `scripts/verify.py`, and 4 independent GitHub Actions CI jobs (`.github/workflows/ci.yml`).
- Implemented Staging & Snapshot Acquisition Controller (`tools/ed-data-sync/`, [ADR 0002](architecture/adr/0002_ed_data_sync_staging_controller_architecture.md), [SDD 0001](architecture/designs/0001_ed_data_sync_staging_controller_sdd.md)) with `sources.toml` registry (`corpus_cache`, `diagnostics`), `SqliteBackupAdapter`, 14-field `.local/data/manifest.json`, and `ed-data-sync` CLI (`pull`, `list`, `select`, `verify`, `prune`).
- Implemented Pipeline 1 (`tools/ed-schema-catalog/`, [ADR 0003](architecture/adr/0003_ed_schema_catalog_pipeline_architecture.md), [SDD 0002](architecture/designs/0002_ed_schema_catalog_pipeline_sdd.md)) reflecting pinned `ed-models==0.2.1` (`412` models, `558` properties, `32+20` `StatusFlags`/`StatusFlags2` bits) into [`data/derived/ed_schema_catalog/schema_catalog.json`](data/derived/ed_schema_catalog/schema_catalog.json) and [`docs/reference/derived/ed_schema_catalog.md`](docs/reference/derived/ed_schema_catalog.md).
- Implemented Pipeline 2 (`tools/ed-corpus-miner/`, [ADR 0004](architecture/adr/0004_ed_corpus_miner_pipeline_architecture.md), [SDD 0003](architecture/designs/0003_ed_corpus_miner_pipeline_sdd.md)) mining staged `corpus_cache` snapshots read-only (`?mode=ro`) into anonymized [`data/derived/ed_corpus_miner/empirical_profile.json`](data/derived/ed_corpus_miner/empirical_profile.json) (separated `event_stats` vs. `snapshot_stats`, 32-bit `StatusFlags`/`StatusFlags2` co-occurrence, dual-mode local/offline CI `check`) and [`docs/reference/derived/ed_corpus_miner_summary.md`](docs/reference/derived/ed_corpus_miner_summary.md).
- Implemented Pipeline 3 (`tools/ed-fidelity-matrix/`, [ADR 0005](architecture/adr/0005_ed_fidelity_matrix_pipeline_architecture.md), [SDD 0004](architecture/designs/0004_ed_fidelity_matrix_pipeline_sdd.md)) scoring and ranking `537` canonical properties offline with `[property_aliases]` deduplication and effective field cadence ($\lambda_{\text{field}} = \lambda_{\text{event}} \times \text{presence\_rate}$), emitting [`property_event_matrix.json`](data/derived/ed_fidelity_matrix/property_event_matrix.json), [`canonical_property_map.md`](docs/reference/derived/canonical_property_map.md), and [`ed_fidelity_matrix_review.md`](docs/reference/derived/ed_fidelity_matrix_review.md).
- Implemented Pipeline 4 (`tools/ed-mutex-resolver/`, [ADR 0006](architecture/adr/0006_ed_mutex_resolver_pipeline_architecture.md), [SDD 0005](architecture/designs/0005_ed_mutex_resolver_pipeline_sdd.md)) validating 8 curated mutex groups with fail-fast empirical contradiction gating, unmapped observed bit drift detection, [`mutex_matrix.json`](data/derived/ed_mutex_resolver/mutex_matrix.json), [`ed_mutex_resolver_review.md`](docs/reference/derived/ed_mutex_resolver_review.md), and Tier-3 runtime lookup module [`src/ed_state_client/_generated/mutex_groups.py`](src/ed_state_client/_generated/mutex_groups.py).
- Implemented Pipeline 5 (`tools/ed-hydration-mapper/`, [ADR 0007](architecture/adr/0007_ed_hydration_mapper_pipeline_architecture.md), [SDD 0006](architecture/designs/0006_ed_hydration_mapper_pipeline_sdd.md)) mapping all 10 `ed-models` companion snapshots to cold-start hydration order, 12 state slices, and 12 lifecycle reset boundaries into [`snapshot_hydration_map.json`](data/derived/ed_hydration_mapper/snapshot_hydration_map.json) and [`snapshot_hydration_map.md`](docs/reference/derived/snapshot_hydration_map.md).
- Authored [RFC 0004](architecture/rfcs/0004_primary_overrides_semantic_curation_and_hitl_governance.md) defining the concept, semantic curation rules, and HITL governance for `[primary_overrides]` in `tools/ed-fidelity-matrix/rules/overrides.toml`.
- Authored [RFC 0005](architecture/rfcs/0005_reducer_authoring_recipe_and_shape_selection_protocol.md) establishing the 6-step Reducer Authoring Recipe, 4-step Shape Cutoff Decision Tree, and 4 mandatory unit test categories.
- Implemented Layer 3 Reducer Compiler (`tools/ed-reducer-compiler/`, [ADR 0008](architecture/adr/0008_ed_reducer_compiler_and_yaml_registry_architecture.md), [SDD 0007](architecture/designs/0007_ed_reducer_compiler_sdd.md)) enforcing `INV-RED-01`..`INV-RED-06` (`tests/architecture/test_reducer_compiler_invariants.py`, `.importlinter`), compiling declarative YAML specs (`location.yaml`, `ship.yaml`) into strictly typed [`src/ed_state_client/_generated/reducers/location.py`](src/ed_state_client/_generated/reducers/location.py) and [`ship.py`](src/ed_state_client/_generated/reducers/ship.py) with 4-category RFC 0005 runtime tests (`tests/unit/test_generated_reducers.py`).
- Implemented runtime hexagonal `GameState` aggregate, stateless CQRS use cases (`ProcessEventUseCase`, `GetGameStateUseCase`), `StateStorePort` + `InMemoryStateStoreAdapter`, `FakeStateStoreAdapter`, and public `EdStateClient` facade (`create_state_client()`, [ADR 0009](architecture/adr/0009_runtime_state_engine_and_facade_architecture.md), [SDD 0008](architecture/designs/0008_runtime_state_engine_and_facade_sdd.md)) passing all 28 hexagonal boundary tests and 47/47 total tests.
