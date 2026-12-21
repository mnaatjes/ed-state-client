---
title: "SDD-011: Production Consumer Contract & Strict Event Typing"
status: "in-progress"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
related_adrs:
  - "architecture/adr/0014_production_consumer_contract_and_strict_event_typing.md"
related_rfcs:
  - "architecture/rfcs/0007_production_consumer_contract_and_strict_event_typing.md"
---

# SDD-011: Production Consumer Contract & Strict Event Typing

## 1. Introduction & Skeptic Justification

`EdStateClient.apply(event: object)` currently accepts raw `dict`s silently because compiled reducers dispatch on `isinstance(event, <ed_models_class>)` and return `state` unchanged for non-matching objects. Static type checkers (`mypy --strict`) cannot catch callers passing `object` or `json.loads()` `dict`s at runtime without both narrowed port/facade signatures and an explicit boundary guard raising `DomainValidationError`.

## 2. Structural & Dynamic Models

### 2.1 Structural Component Model

```mermaid
flowchart LR
    Caller["Consumer / ed-event-client"] -->|"HydratedEvent"| Facade["EdStateClient.apply() / hydrate()"]
    Facade -->|"ApplyEventPort"| UseCase["ApplyEventUseCase"]
    UseCase -->|"Guard: reject dict/str/bytes/list"| Domain["reduce_game_state()"]
    UseCase -.->|"DomainValidationError"| Caller
```

### 2.2 Dynamic Validation Flow

```mermaid
sequenceDiagram
    participant C as Consumer
    participant F as EdStateClient
    participant U as ApplyEventUseCase
    C->>F: apply(raw_dict)
    F->>U: apply_event(raw_dict)
    U-->>C: raise DomainValidationError
    C->>F: apply(HydratedEvent)
    F->>U: apply_event(HydratedEvent)
    U-->>F: updated GameState
```

## 3. Detailed Design

1. **Typed Event Alias (`state_port.py`):**
   * Define `HydratedEvent` (e.g., `JournalEvent | StatusTelemetry | GameProcessEvent` or a structural `Protocol` / union compatible with `ed_models` + `GameProcessEvent`) in `core/ports/driving/state_port.py` while respecting `HEXA-TRUTH-18` (strict port import whitelist) or keeping `object` on domain ports if `ed_models` is not in port whitelist — wait: `core/ports/` is checked by `test_boundaries.py` (`HEXA-TRUTH-18`). If `ed_models` is not whitelisted in `core/ports/`, narrow `EdStateClient.apply()` in `adapters/driving/state_client.py` (or add a `HydratedEvent` Protocol in `core/ports/driving/state_port.py` with `timestamp: str` / `event: str` or `Protocol`).
2. **Runtime Boundary Guard (`apply_event.py`):**
   * In `ApplyEventUseCase.execute()` (or `apply_event()`), check `if isinstance(event, (dict, str, bytes, list)): raise DomainValidationError(...)` so both `EdStateClient.apply()` and direct `ApplyEventPort` callers are protected.
3. **Diátaxis Consumer Documentation:**
   * `docs/reference/consumer_contract.md`: Formal specification of the 3 consumer rules (hydrated inputs, immutable snapshots, non-blocking subscribers) and `DomainValidationError` behavior.
   * `docs/how-to/integrate_ed_event_client.md`: Practical guide wiring `ed-event-client` -> `ed-state-client`.

## 4. Phased PR Sequencing & Verification

### Phase 1: Boundary Guard & Type Hints
* Add `DomainValidationError` guard in `ApplyEventUseCase`, narrow `EdStateClient.apply()` / `hydrate()` signatures (respecting `HEXA-TRUTH-18` and `import-linter`), and add unit tests in `tests/unit/test_state_client_facade.py` for `dict`, `str`, `bytes`, and `list` rejection.
* **Verify:** `uv run python scripts/verify.py` passes with all 52+ tests and 6 `import-linter` contracts.

### Phase 2: Diátaxis Consumer Docs
* Author `docs/reference/consumer_contract.md` and `docs/how-to/integrate_ed_event_client.md`.
* **Verify:** Markdown hygiene (`Rule 6.1` / `Rule 6.2`) and `scripts/verify.py` pass.
