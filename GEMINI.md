# Context & Developer Guide: `ed-state-client`

Deterministic reactive state projection client for Elite Dangerous telemetry

## Tooling & Verification Commands

```bash
.venv/bin/ruff check .
.venv/bin/mypy src/ scripts/ tests/
.venv/bin/lint-imports
.venv/bin/pytest
```

## Public Surfaces & Availability

* **Python Interpreter:** `.venv/bin/python` (`Python >=3.13`)
* **Facade (`__all__`):** 9 exports (`Container, EdStateClient, GameProcessSlice, GameState, LocationState, ShipState`, ...)
* **CLI:** None
* **MCP:** None

## Key Documentation Paths

* `docs/how-to/integrate_ed_event_client.md`
* `docs/reference/consumer_contract.md`
* `docs/reference/derived/canonical_property_map.md`
* `docs/reference/derived/compiled_reducers.md`
* `docs/reference/derived/coverage_opportunities.md`
* `architecture/README.md`
* `architecture/adr/0001_automated_enforcement_of_derivation_and_staging_invariants.md`
* `architecture/adr/0002_ed_data_sync_staging_controller_architecture.md`
* `architecture/adr/0003_ed_schema_catalog_pipeline_architecture.md`
* `architecture/adr/0004_ed_corpus_miner_pipeline_architecture.md`
