---
title: "ADR 0014: Production Consumer Contract & Strict Event Typing"
status: "Accepted"
tags: ["adr", "architecture", "consumer-contract", "typing", "ed-models", "validation", "rfc-0007"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
traceability:
  rfcs:
    - "../rfcs/0007_production_consumer_contract_and_strict_event_typing.md"
  adrs:
    - "0009_runtime_state_engine_and_facade_architecture.md"
    - "0010_game_process_lifecycle_state_slice.md"
---

# ADR 0014: Production Consumer Contract & Strict Event Typing

## 1. Context and Problem Statement

`EdStateClient.apply(event: object)` and `ApplyEventPort.apply_event(event: object)` currently accept `object` without runtime type validation. Because compiled reducers dispatch strictly on `isinstance(event, <ed_models_class>)`, passing raw `dict` payloads results in a silent no-op. [RFC 0007](../rfcs/0007_production_consumer_contract_and_strict_event_typing.md) evaluated failing loudly at the boundary (Option A) versus auto-hydrating inside `ed-state-client` (Option B), and **Option A** was approved.

## 2. Decision Drivers

1. **Fail Loudly at the Boundary:** Raw `dict`, `str`, `bytes`, or `list` inputs must raise `DomainValidationError` immediately instead of silently no-oping.
2. **Pure Package Boundaries:** `ed-client-core` / `ed-event-client` own stream hydration into `ed-models`; `ed-state-client` remains purely a typed state reducer.
3. **Explicit Consumer Contract:** Enforce the contract in both code (type hints + runtime guard) and Diátaxis documentation (`docs/`).

## 3. Considered Options

1. **Option A — Strict Contract + `DomainValidationError` Guard (Chosen):** Narrow `apply()` / `ApplyEventPort` type hints, raise `DomainValidationError` on raw `dict`/`str`/`bytes`/`list`, and document consumer rules in `docs/`.
2. **Option B — Auto-Hydrate Inside `ed-state-client`:** Parse raw `dict`s inside `EdStateClient`.

## 4. Decision Outcome

Chosen option: **Option A**.

### Positive Consequences

* Eliminates silent no-op bugs when callers forget to hydrate events.
* Keeps `ed-state-client` free of JSON parsing and `ed-client-core` coupling.
* Establishes clear, documented expectations for downstream consumers (`ed-integration-smoke`, UI clients).

### Negative Consequences

* Callers passing raw `dict`s (e.g., offline replay workers) must hydrate via `ed_models` / `ed_client_core` first.

## 5. Validation & Touchpoints

* `src/ed_state_client/core/ports/driving/state_port.py` (`ApplyEventPort` type hints)
* `src/ed_state_client/core/use_cases/apply_event.py` & `src/ed_state_client/adapters/driving/state_client.py` (`DomainValidationError` guard)
* `tests/unit/test_state_client_facade.py` (rejection tests for `dict`, `str`, `bytes`, `list`)
* `docs/reference/consumer_contract.md` & `docs/how-to/integrate_ed_event_client.md`
