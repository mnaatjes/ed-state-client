---
title: "Production Consumer Contract"
tags: ["reference", "consumer-contract", "api", "ed-models"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
---

# Production Consumer Contract

`ed-state-client` is a pure reactive state projection library. Production consumers must adhere to three contract rules:

1. **Hydrated Inputs Only:** Pass only hydrated `ed_models` (`JournalEvent`, `StatusTelemetry`) or `GameProcessEvent` instances to `EdStateClient.apply()` and `EdStateClient.hydrate()`. Passing raw `dict`, `str`, `bytes`, or `list` payloads raises `DomainValidationError`.
2. **Immutable Snapshots:** Treat `GameState` and all state slices (`LocationState`, `ShipState`, `SystemExplorationState`, `GameProcessSlice`) as immutable snapshots.
3. **Non-Blocking Subscribers:** Keep callbacks registered via `EdStateClient.subscribe()` synchronous, fast, and non-blocking.
