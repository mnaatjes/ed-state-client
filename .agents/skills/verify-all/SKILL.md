---
name: verify-all
description: Run the full local verification pipeline for ed-state-client before finishing any change.
---

# Verify All (`ed-state-client`)

Run these commands from the repository root and report exact results:

```bash
.venv/bin/ruff check .
.venv/bin/mypy src/ scripts/ tests/
.venv/bin/lint-imports
.venv/bin/pytest
```
