"""Immutable intermediate representations (IRs) for Pipeline 5 (SDD 0006)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class HydrationError(RuntimeError):
    """Raised when Stage 1–4 validation, referential integrity, or synthesis fails."""


@dataclass(frozen=True)
class SnapshotRuleSpec:
    """Declarative mapping for one companion snapshot model."""

    model_name: str
    companion_file: str
    target_slice: str
    hydration_priority: int
    trigger_events: tuple[str, ...]


@dataclass(frozen=True)
class LifecycleResetSpec:
    """Declarative lifecycle boundary event and transient state slices it clears."""

    event_name: str
    clears_slices: tuple[str, ...]
    rationale: str


@dataclass(frozen=True)
class HydrationRules:
    """Complete Class-2 rules parsed from rules/hydration_rules.toml."""

    state_slices: frozenset[str]
    snapshots: tuple[SnapshotRuleSpec, ...]
    lifecycle_resets: tuple[LifecycleResetSpec, ...]


@dataclass(frozen=True)
class ValidatedInputs:
    """Stage 1 output: verified Layer 1 payloads, fingerprints, evidence, and rules."""

    ed_models_version: str
    telemetry_producer_versions: tuple[str, ...]
    input_fingerprints: dict[str, str]
    source_evidence: dict[str, Any]
    schema_payload: dict[str, Any]
    empirical_payload: dict[str, Any]
    rules: HydrationRules


@dataclass(frozen=True)
class ExtractedHydration:
    """Stage 2 output: schema model sets and empirical snapshot/trigger observations."""

    inputs: ValidatedInputs
    all_models: frozenset[str]
    snapshot_models: frozenset[str]
    observed_snapshot_counts: dict[str, int]
    observed_triggers: dict[tuple[str, str], int]


@dataclass(frozen=True)
class ResolvedSnapshotMapping:
    """Validated companion snapshot contract with overlaid empirical evidence."""

    model_name: str
    companion_file: str
    target_slice: str
    hydration_priority: int
    trigger_events: tuple[str, ...]
    observed_snapshot_count: int
    observed_trigger_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "companion_file": self.companion_file,
            "hydration_priority": self.hydration_priority,
            "model_name": self.model_name,
            "observed_snapshot_count": self.observed_snapshot_count,
            "observed_trigger_counts": dict(sorted(self.observed_trigger_counts.items())),
            "target_slice": self.target_slice,
            "trigger_events": list(self.trigger_events),
        }


@dataclass(frozen=True)
class ResolvedLifecycleReset:
    """Validated lifecycle reset boundary contract."""

    event_name: str
    clears_slices: tuple[str, ...]
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "clears_slices": list(self.clears_slices),
            "event_name": self.event_name,
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class UncuratedTrigger:
    """Observed empirical Journal -> Snapshot trigger pair not yet listed in rules."""

    journal_event: str
    snapshot_event: str
    observed_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "journal_event": self.journal_event,
            "observed_count": self.observed_count,
            "snapshot_event": self.snapshot_event,
        }


@dataclass(frozen=True)
class ResolvedHydrationMap:
    """Stage 3 output: deterministic hydration order, reset contracts, and HITL drift lists."""

    inputs: ValidatedInputs
    cold_start_order: tuple[str, ...]
    snapshots: dict[str, ResolvedSnapshotMapping]
    lifecycle_resets: dict[str, ResolvedLifecycleReset]
    state_slices: tuple[str, ...]
    unmapped_schema_snapshots: tuple[str, ...]
    uncurated_empirical_triggers: tuple[UncuratedTrigger, ...]
    summary: dict[str, int]
