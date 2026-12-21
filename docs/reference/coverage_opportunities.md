---
title: "Reducer Coverage Opportunities (Empirical Variance Reference)"
tags: ["reference", "reducers", "coverage", "diagnostics", "telemetry"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
---

# Reducer Coverage Opportunities (Empirical Variance Reference)

This reference table summarizes empirical `reducer_variances` observations (`has_variance = 1`) mined from `ed-integration-smoke/.local/db/diagnostics.db` (`42,965` total rows). Use this table as Human-in-the-Loop (HITL) input when deciding which events or fields to add to `tools/ed-reducer-compiler/rules/reducers/*.yaml`.

## Observed Variance & Unmapped Key Opportunities

| Variance Type | Event Name | Target Slice | Target Field | Count | Notes / Actionability |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `unmapped_key_match` | `Scan` | `LocationState` | `body_id` | 8,947 | `Scan` carries `BodyID`; evaluate whether `LocationState` should track scanned body or ignore. |
| `unmapped_key_match` | `Scan` | `LocationState` | `star_system` | 8,947 | `Scan` carries `StarSystem`; low priority if `Location`/`FSDJump` already own system. |
| `unmapped_key_match` | `Scan` | `LocationState` | `system_address` | 8,947 | `Scan` carries `SystemAddress`; same as above. |
| `unmapped_key_match` | `Scan` | `SystemExplorationState` | `star_system` | 3,698 | Candidate for `exploration.yaml` if `Scan` should hydrate `SystemExplorationState`. |
| `candidate_missed_update` | `FSSBodySignals` | `LocationState` | `body_id` | 990 | `FSSBodySignals` carries `BodyID`; evaluate for `SystemExplorationState` rather than `LocationState`. |
| `candidate_missed_update` | `FSSBodySignals` | `LocationState` | `system_address` | 990 | `FSSBodySignals` carries `SystemAddress`. |
| `candidate_missed_update` | `FSDJump` | `LocationState` | `body_id` | 832 | `FSDJump` already mapped in `location.yaml`; verify `reducer_audit_worker` hydration. |
| `candidate_missed_update` | `FSDJump` | `LocationState` | `star_system` | 832 | Same as above. |
| `candidate_missed_update` | `FSDJump` | `LocationState` | `system_address` | 832 | Same as above. |
| `unmapped_key_match` | `FSDJump` | `LocationState` | `body` | 832 | `FSDJump` carries `Body`; mapped in `location.yaml`. |
| `missed_update` | `FSDJump` | `LocationState` | `star_system` | 682 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
| `candidate_missed_update` | `FSSDiscoveryScan` | `LocationState` | `system_address` | 493 | `FSSDiscoveryScan` carries `SystemAddress`; owned by `SystemExplorationState`. |
| `missed_update` | `Scan` | `LocationState` | `body_id` | 478 | Unmapped `Scan` event. |
| `candidate_missed_update` | `FSDJump` | `SystemExplorationState` | `star_system` | 375 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
| `candidate_missed_update` | `FSSDiscoveryScan` | `SystemExplorationState` | `body_count` | 242 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
| `candidate_missed_update` | `FSSDiscoveryScan` | `SystemExplorationState` | `non_body_count` | 193 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
| `candidate_missed_update` | `FSSDiscoveryScan` | `SystemExplorationState` | `progress` | 193 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
| `missed_update` | `Location` | `LocationState` | `star_system` | 147 | Verify after fixing `reducer_audit_worker` raw `dict` hydration. |
