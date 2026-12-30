---
name: run-state-client-tools
description: Run internal ed-state-client generator, compiler, and audit tools under tools/ when adding or updating state slices.
---

# Run State Client Tools

Use the internal `tools/` CLIs when adding or auditing state slices and reducers:

## Available Tools

* `ed-corpus-mine` (`tools/ed-corpus-miner/src/ed_corpus_miner/cli.py`)
* `ed-coverage-audit` (`tools/ed-coverage-auditor/src/ed_coverage_auditor/cli.py`)
* `ed-data-sync` (`tools/ed-data-sync/src/ed_data_sync/cli.py`)
* `ed-fidelity-matrix` (`tools/ed-fidelity-matrix/src/ed_fidelity_matrix/cli.py`)
* `ed-hydration-map` (`tools/ed-hydration-mapper/src/ed_hydration_mapper/cli.py`)
* `ed-mutex-resolve` (`tools/ed-mutex-resolver/src/ed_mutex_resolver/cli.py`)
* `ed-reducer-compile` (`tools/ed-reducer-compiler/src/ed_reducer_compiler/cli.py`)
* `ed-schema-catalog` (`tools/ed-schema-catalog/src/ed_schema_catalog/cli.py`)

## Typical Usage

```bash
.venv/bin/python -m ed_coverage_auditor.cli --help
.venv/bin/python -m ed_reducer_compiler.cli --help
```

After generating or updating slices, run `verify-all` and confirm new slice types are exported in `src/ed_state_client/__init__.py`.
