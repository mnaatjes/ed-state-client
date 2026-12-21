---
title: "RFC 0007: Production Consumer Contract & Strict Event Typing"
tags: ["rfc", "architecture", "consumer-contract", "typing", "ed-models", "validation"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
status: "accepted"
traceability:
  rfcs:
    - "0005_reducer_authoring_recipe_and_shape_selection_protocol.md"
  adrs:
    - "../adr/0009_runtime_state_engine_and_facade_architecture.md"
    - "../adr/0010_game_process_lifecycle_state_slice.md"
---

# RFC 0007: Production Consumer Contract & Strict Event Typing

## 1. Context & Problem Statement

`EdStateClient.apply(event: object)` and `ApplyEventPort.apply_event(event: object)` currently accept `object` without runtime type validation. Because compiled reducers dispatch strictly on `isinstance(event, <ed_models_class>)` (for example, `Location`, `FSDJump`, `CarrierJump`), passing a raw `dict` (such as `json.loads(...)` in `ed-integration-smoke`'s `reducer_audit_worker.py`) results in a **silent no-op**: every `isinstance(...)` branch returns `False`, `GameState` remains unchanged, and no error is raised.

---

## 2. Decision Drivers

1. **Fail Loudly at the Boundary:** Raw `dict`, `str`, `bytes`, or `list` payloads must never silently no-op inside `EdStateClient.apply()`.
2. **Clear Ownership:** `ed-client-core` / `ed-event-client` own stream hydration into `ed-models` dataclasses; `ed-state-client` owns pure state reduction over hydrated events.
3. **Explicit Consumer Contract:** Production consumers must have both code-level enforcement (type hints + runtime guard) and Diátaxis documentation (`docs/reference/` and `docs/how-to/`).

---

## 3. Considered Options

| Option | Summary | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **Option A: Strict Contract + `DomainValidationError` Guard** | Narrow `apply()` / `ApplyEventPort` type hints, raise `DomainValidationError` on raw `dict`/`str`/`bytes`/`list`, and document consumer rules in `docs/`. | Fails fast on misuse; preserves `ed-state-client` purity (zero JSON parsing/hydration). | Callers passing raw `dict`s (e.g., `reducer_audit_worker.py`) must hydrate first. |
| **Option B: Auto-Hydrate `dict`s Inside `ed-state-client`** | Accept raw `dict`s and hydrate them inside `EdStateClient`. | Tolerates unhydrated callers. | Duplicates `ed-client-core` hydration logic and blurs package boundaries. |

**Recommended Option:** **Option A** — enforce the strict consumer contract at the `EdStateClient` boundary.

---

## 4. Production Consumer Rules

1. **Hydrated Inputs Only:** Pass only hydrated `ed_models` (`JournalEvent`, `StatusTelemetry`) or `GameProcessEvent` instances to `apply()` / `hydrate()`. Never pass raw `dict`s.
2. **Immutable Snapshots:** Treat `GameState` and all state slices (`LocationState`, `ShipState`, `SystemExplorationState`, `GameProcessSlice`) as immutable snapshots.
3. **Non-Blocking Subscribers:** Keep `subscribe()` callbacks synchronous, fast, and non-blocking.

---

## 5. Proposed Implementation

1. **Runtime Guard:** Raise `DomainValidationError` in `EdStateClient.apply()` (or `ApplyEventUseCase`) when `isinstance(event, (dict, str, bytes, list))`.
2. **Narrowed Type Hints:** Replace `object` with a typed union/protocol alias on `EdStateClient.apply()`, `hydrate()`, and `ApplyEventPort`.
3. **Diátaxis Documentation:** Add `docs/reference/consumer_contract.md` and a `docs/how-to/` integration guide showing `ed-event-client` -> `ed-state-client` wiring.
