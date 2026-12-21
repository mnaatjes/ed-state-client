---
title: "Integrate ed-event-client with ed-state-client"
tags: ["how-to", "integration", "ed-event-client", "ed-state-client"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
---

# Integrate `ed-event-client` with `ed-state-client`

`ed-event-client` (via `ed-client-core`) hydrates raw `ed-telemetry` JSON frames into typed `ed_models` dataclasses before `ed-state-client` reduces them into `GameState`.

1. Create `state_client = create_state_client()`.
2. Register `ed-event-client` handlers for `GameProcessEvent`, `JournalEvent`, and `StatusTelemetry`.
3. Forward each hydrated event directly to `state_client.apply(event)` (never pass raw `dict`s).
