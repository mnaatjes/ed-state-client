---
title: "State Lifecycle, Regime Modeling, and Empirical Derivation"
tags: ["architecture", "state-modeling", "statecharts", "stream-processing", "process-mining"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
---

# State Lifecycle, Regime Modeling, and Empirical Derivation

When building an event-driven state projection like `ed-state-client`, a common failure mode is treating every field as **sticky forever**—meaning once a field is set by an event, it stays populated until another event overwrites it. In *Elite Dangerous* telemetry, this causes stale data (for example, `body` and `body_id` remaining populated while a ship is in supercruise transit between planets).

This note explains three established engineering patterns for modeling **when state is valid** and **how to derive those rules from event logs**.

---

## 1. Harel Statecharts (Entry/Exit Actions & Orthogonal Regions)

A **Harel Statechart** is an extension of a classic state machine designed for complex systems where multiple things happen at once.

### Plain-Language Concept

Instead of storing all variables in one flat bag, a statechart groups variables into **modes** (states):

- **Entry Action (`on_enter`):** Code that runs automatically when entering a mode (e.g., setting `body` when entering `OrbitalCruise` via `ApproachBody`).
- **Exit Action (`on_exit`):** Code that runs automatically when leaving a mode (e.g., clearing `body = None` when leaving `OrbitalCruise` via `LeaveBody` or `SupercruiseEntry`).
- **Orthogonal Regions:** Independent sub-machines that run side-by-side without interfering with each other. For example:
  - *Flight Regime Region:* `Docked` ↔ `NormalSpace` ↔ `Supercruise` ↔ `Witchspace`
  - *Ship Health Region:* `Hull` / `Shields` / `Fuel`

### Why It Matters for `ed-state-client`

If `body` and `body_id` belong to the `InOrbitalInstance` or `AtBody` mode, then **exiting** that mode (`SupercruiseEntry`, `LeaveBody`) naturally triggers an `on_exit` reset—preventing stale planetary data from leaking into `Supercruise` transit.

---

## 2. Stream-Table Duality & Temporal Validity (Kafka / Flink / Materialize)

In modern stream-processing systems (such as Apache Kafka, Apache Flink, and Materialize), **Stream-Table Duality** describes how a continuous stream of events turns into a queryable "current state" table.

### Plain-Language Concept

Not all fields in a state table have the same **temporal validity** (how long a value remains true):

1. **Continuous / Sampled Telemetry:** Periodic snapshots of a changing measurement (e.g., `StatusTelemetry` fuel, latitude, longitude). Each new sample replaces the previous one.
2. **Sticky / Session-Scoped Facts:** Values that remain true until explicitly changed by a new fact (e.g., `star_system` remains valid until `FSDJump`).
3. **Regime-Bound / Bracketed Facts:** Values that are only true **between** an opening event and a closing event (e.g., `station_name` between `Docked` and `Undocked`, or `body` between `ApproachBody` and `LeaveBody`).

### Why It Matters for `ed-state-client`

Our reducer rules currently model **writers** (`on: Event` → `set: field`), which works for sticky facts and continuous telemetry, but omits **invalidators** (`cleared_by: Event`) needed for regime-bound facts.

---

## 3. Formal Derivation from Event Logs (Process Mining / Bracket Detection)

Rather than guessing which fields are continuous, sticky, or regime-bound, we can derive these attributes empirically from recorded event logs (`corpus_cache`).

### Plain-Language Concept

1. **Cadence Analysis ($\lambda$):**
   - Measure how often a field is emitted per unit time.
   - High, steady cadence indicates **continuous telemetry** (e.g., `StatusTelemetry`).
   - Low, bursty cadence tied to specific transitions indicates **event-driven state**.
2. **Bracket Detection (Transition Pairing):**
   - Scan event sequences for pairs $(E_{\text{open}}, E_{\text{close}})$ where $E_{\text{open}}$ sets field $X$, and $E_{\text{close}}$ consistently follows later *without* $X$ (e.g., `ApproachBody` → `LeaveBody`, `SupercruiseExit` → `SupercruiseEntry`, `Docked` → `Undocked`).
   - Any field $X$ bounded by such a pair is **regime-bound** and should be cleared when $E_{\text{close}}$ arrives.

---

## Summary

| Pattern | Core Idea | Application in `ed-state-client` |
| :--- | :--- | :--- |
| **Harel Statecharts** | Group fields by mode; clear on `on_exit` | Clear `body`/`body_id` on `SupercruiseEntry` and `LeaveBody` |
| **Stream-Table Duality** | Classify fields by temporal validity | Distinguish continuous (`StatusTelemetry`), sticky (`star_system`), and regime-bound (`body`) |
| **Bracket Detection** | Mine $(E_{\text{open}}, E_{\text{close}})$ pairs from logs | Automatically discover `cleared_by` rules from `corpus_cache` |
