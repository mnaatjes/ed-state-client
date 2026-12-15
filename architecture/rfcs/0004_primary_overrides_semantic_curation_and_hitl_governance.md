---
title: "RFC 0004: `[primary_overrides]` — Semantic Curation & HITL Governance for Property Fidelity Ranking"
tags: ["rfc", "architecture", "ed-fidelity-matrix", "primary-overrides", "hitl", "derivation-pipeline"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
traceability:
  rfcs:
    - "0001_ed_state_client_deterministic_derivation_architecture.md"
    - "0002_canonical_deterministic_derivation_pipeline_blueprint.md"
  adrs:
    - "../adr/0005_ed_fidelity_matrix_pipeline_architecture.md"
---

# RFC 0004: `[primary_overrides]` — Semantic Curation & HITL Governance for Property Fidelity Ranking

## 1. Plain-Language Summary

When *Elite Dangerous* writes game telemetry, many field names (such as `Ship`, `StarSystem`, `StationName`, and `MarketID`) appear in **dozens of different events**. Pipeline 3 ([`tools/ed-fidelity-matrix/`](../../tools/ed-fidelity-matrix/)) ranks those events mathematically using schema strictness, source authority, field presence rate, and how often each event fires.

Math alone cannot know **who or what an event is talking about**. For example, the field `Ship` appears in both:

- **`ShipTargeted`** (every enemy or NPC ship you target in combat — fired `152` times in our staged snapshot), and
- **`Loadout`** (your own ship's configuration — fired `4` times).

Pure statistics rank `ShipTargeted` #1 (`0.5783`) ahead of `Loadout` (`0.5388`). If a state reducer trusted that ranking blindly, targeting an enemy ship would overwrite the player's own ship type.

**`[primary_overrides]`** in [`tools/ed-fidelity-matrix/rules/overrides.toml`](../../tools/ed-fidelity-matrix/rules/overrides.toml) is the declarative Human-in-the-Loop (HITL) control mechanism that lets an engineer pin the **semantically authoritative primary writer** for a contested property while preserving deterministic, schema-validated fallback rankings.

---

## 2. Why Statistical Ranking Alone Is Insufficient

Pipeline 3 computes a deterministic composite score ([ADR 0005](../adr/0005_ed_fidelity_matrix_pipeline_architecture.md)):

$$S_{\text{fidelity}}(p, w) = 0.30 \cdot S_{\text{schema}} + 0.25 \cdot S_{\text{authority}} + 0.25 \cdot S_{\text{presence}} + 0.20 \cdot S_{\text{cadence}}$$

This formula excels at separating live high-frequency sources (`StatusTelemetry`) from sparse optional events, and separating `100%`-presence writers from `0%`-presence writers. However, three classes of **semantic ambiguity** exist in *Elite Dangerous* telemetry that statistics cannot resolve:

| Ambiguity Class | Concrete Example from `ed_fidelity_matrix_review.md` | Why Pure Math Fails |
| :--- | :--- | :--- |
| **1. Self vs. External Entity** | `Ship` (`ShipTargeted` `0.5783` > `Loadout` `0.5388`)<br>`Faction` (`ShipTargeted` `0.5783` > `Location` / `FSDJump`) | Combat/scanning events describe *other* ships or NPCs and fire far more frequently than player-state events. |
| **2. Passive Screen vs. State Transition** | `StarSystem` (`Shipyard` `0.5782` > `FSDJump` / `Location`)<br>`StationName` (`Shipyard` `0.5782` > `Docked`) | Companion station screens (`Shipyard`, `Market`) have higher `S_authority` (`0.85`) than discrete Journal transitions (`0.70`), even though `FSDJump` and `Docked` establish the state. |
| **3. Context-Dependent Field Reuse** | `SystemAddress` (`FSSSignalDiscovered` `0.6667` > `FSDJump`) | Signal discovery bursts fire hundreds of times inside a system, outscoring the single `FSDJump` / `Location` event that actually changed the system. |

---

## 3. Role & Contract of `[primary_overrides]`

In [`tools/ed-fidelity-matrix/rules/overrides.toml`](../../tools/ed-fidelity-matrix/rules/overrides.toml):

```toml
[primary_overrides]
# Format: <CanonicalPropertyName> = "<AuthoritativeModelName>"
# Example:
# Ship = "Loadout"
# StarSystem = "FSDJump"
```

### 3.1 Behavioral Semantics
1. **Promotion Without Erasure:** Declaring `Property = "ModelA"` promotes `ModelA` to index `0` (`primary`) in `property_event_matrix.json` and sets `"override_applied": true`. All remaining candidate writers stay sorted by composite score in `fallbacks`.
2. **Fail-Fast Schema Validation:** Stage 3 (`fidelity_scorer.py`) strictly verifies that:
   - `Property` is not simultaneously in `[ignored_properties]`,
   - `Property` exists in `schema_catalog.json`, and
   - `ModelA` is a genuine schema-declared candidate writer for `Property`.
   Any typo or upstream `ed-models` removal fails `ed-fidelity-matrix build` and `ed-fidelity-matrix check` immediately.
3. **Full Audit Visibility:** Every active override is surfaced in its own `## Active Domain Overrides` table in [`docs/reference/derived/ed_fidelity_matrix_review.md`](../../docs/reference/derived/ed_fidelity_matrix_review.md) and marked `*(override)*` in [`docs/reference/derived/canonical_property_map.md`](../../docs/reference/derived/canonical_property_map.md).

---

## 4. Curation Protocol: How to Choose Overrides Accurately

To prevent arbitrary or over-engineered overrides, engineers **must** follow four strict rules when editing `[primary_overrides]`:

### Rule 1 — Curate Only Mapped Runtime State Properties (Minimal Surface)
Do **not** attempt to curate all 256 multi-writer properties up front. Add a `[primary_overrides]` entry **only** when the property is actively being wired into a runtime state slice in `src/ed_state_client/` (i.e., paired with a `[mapped_state_paths]` entry and reducer unit tests).

### Rule 2 — Apply the "Self vs. External Entity" Filter
If the top-ranked mathematical writer describes an *external* entity (a targeted ship, scanned body, mission giver, or signal source) rather than the player's own state, override it to the canonical player-state writer (`Loadout`, `LoadGame`, `FSDJump`, `Location`, `Docked`).

### Rule 3 — Prefer State-Transition Authority Over Passive Menus
When a passive station snapshot (`Shipyard`, `Market`, `Outfitting`) outscores a discrete state-transition event (`FSDJump`, `Location`, `Docked`), prefer the state-transition event for location/docking identity fields (`StarSystem`, `SystemAddress`, `StationName`, `MarketID`) because transition events fire reliably even when the commander never opens station menus.

### Rule 4 — Never Add Redundant Overrides
If automatic scoring already selects the semantically correct primary writer (for example, `StatusTelemetry` for `Flags` and `FuelMain`, `Loadout` for `ShipID`, `HullDamage` for `Health`), **do not** add an entry to `[primary_overrides]`. Keeping `[primary_overrides]` minimal ensures statistical shifts remain visible as empirical corpora grow.

---

## 5. Incremental HITL Workflow

```mermaid
flowchart LR
    A["Design Runtime State Slice\n(src/ed_state_client/)"] --> B["Inspect Contested Props in\ned_fidelity_matrix_review.md"]
    B --> C{"Is Automatic\nPrimary Correct?"}
    C -- "Yes" --> D["Add only [mapped_state_paths]\nin rules/overrides.toml"]
    C -- "No" --> E["Add [primary_overrides] +\n[mapped_state_paths]"]
    D --> F["uv run ed-fidelity-matrix build\n+ PR Review of Diff"]
    E --> F
```

### PR Review Checklist for Any `[primary_overrides]` Change
1. Does the PR explain *why* the mathematically top-ranked writer is semantically wrong?
2. Is the overridden property paired with a real `[mapped_state_paths]` target (or planned slice)?
3. Does `uv run ed-fidelity-matrix check` and `uv run python scripts/verify.py` pass cleanly?

---

## 6. Related Documents

- [RFC 0001: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](0001_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0002: Canonical Deterministic Derivation Pipeline Architecture](0002_canonical_deterministic_derivation_pipeline_blueprint.md)
- [ADR 0005: Pipeline 3 — Property-to-Event Fidelity Matrix](../adr/0005_ed_fidelity_matrix_pipeline_architecture.md)
- [SDD 0004: `tools/ed-fidelity-matrix/` Implementation Design](../designs/0004_ed_fidelity_matrix_pipeline_sdd.md)
