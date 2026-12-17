---
title: "Known Issues Ledger (`ed-state-client`)"
tags: ["risk", "known-issues", "ed-state-client", "reducers"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
---

# Known Issues Ledger (`ed-state-client`)

## KI-001: `ShipState` Fuel Overwritten with `0.0` While Commander Is On Foot

- **Status:** `UNRESOLVED`
- **Discovered:** `2026-12-17` (live smoke test on `michael-desktop` via `ed-integration-smoke/scripts/watch_state.py`)
- **Affected Slice:** `ShipState` (`fuel_main`, `fuel_reservoir` in `src/ed_state_client/_generated/reducers/ship.py` / `rules/reducers/ship.yaml`)
- **Deferred Until:** Authoring of the Odyssey On-Foot reducer slice

### Symptom

When the Commander docks and disembarks on foot in *Elite Dangerous: Odyssey*, `ShipState.fuel_main` and `ShipState.fuel_reservoir` drop from their true values (e.g., `9.18` / `0.193497`) to `0.0` / `0.0`.

### Root Cause

While the Commander is on foot (`StatusFlags2` OnFoot bit set), Frontier's `Status.json` omits the `Fuel` object. `ed_models.StatusTelemetry` defaults missing `fuel_main` and `fuel_reservoir` fields to `0.0`, and the compiled `reduce_ship()` reducer unconditionally writes those `0.0` values onto `ShipState`.

### Planned Remediation

When implementing the On-Foot reducer slice (and extending `ed-reducer-compiler` guard support), guard `StatusTelemetry` ship-fuel updates so frames with `Flags2` OnFoot active (or absent `Fuel`) do not overwrite the parked ship's last known `fuel_main` and `fuel_reservoir`.
