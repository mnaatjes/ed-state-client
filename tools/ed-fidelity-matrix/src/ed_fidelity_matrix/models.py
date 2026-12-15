"""Immutable intermediate representations (IRs) for Pipeline 3 (SDD 0004)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class FidelityError(RuntimeError):
    """Raised when Stage 1–4 validation, extraction, scoring, or synthesis fails."""


@dataclass(frozen=True)
class OverrideRules:
    """Declarative Class-2 rules loaded from rules/overrides.toml."""

    ignored_properties: frozenset[str]
    property_aliases: dict[str, str]
    primary_overrides: dict[str, str]
    mapped_state_paths: dict[str, str]


@dataclass(frozen=True)
class ValidatedInputs:
    """Stage 1 output: verified Layer 1 payloads, fingerprints, and carried-over evidence."""

    ed_models_version: str
    telemetry_producer_versions: tuple[str, ...]
    input_fingerprints: dict[str, str]
    source_evidence: dict[str, Any]
    schema_payload: dict[str, Any]
    empirical_payload: dict[str, Any]
    rules: OverrideRules


@dataclass(frozen=True)
class CandidateWriterInput:
    """One schema-declared candidate writer model for a domain property."""

    model_name: str
    category: str
    type_str: str
    is_nullable: bool
    has_default: bool


@dataclass(frozen=True)
class EmpiricalMetric:
    """Observed empirical statistics for a single event or companion snapshot."""

    count: int
    cadence_per_hour: float
    field_presence_rates: dict[str, float]


@dataclass(frozen=True)
class ExtractedFoundation:
    """Stage 2 output: normalized schema candidate writers + empirical metrics."""

    inputs: ValidatedInputs
    property_writers: dict[str, tuple[CandidateWriterInput, ...]]
    event_metrics: dict[str, EmpiricalMetric]
    snapshot_metrics: dict[str, EmpiricalMetric]


@dataclass(frozen=True)
class ScoredWriter:
    """Composite fidelity score breakdown for one candidate writer of a property."""

    model_name: str
    category: str
    type_str: str
    is_nullable: bool
    has_default: bool
    empirical_observed: bool
    observed_count: int
    cadence_per_hour: float
    field_presence_rate: float | None
    score_schema: float
    score_authority: float
    score_presence: float
    score_cadence: float
    composite_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "cadence_per_hour": self.cadence_per_hour,
            "category": self.category,
            "composite_score": self.composite_score,
            "empirical_observed": self.empirical_observed,
            "field_presence_rate": self.field_presence_rate,
            "has_default": self.has_default,
            "is_nullable": self.is_nullable,
            "model_name": self.model_name,
            "observed_count": self.observed_count,
            "score_authority": self.score_authority,
            "score_cadence": self.score_cadence,
            "score_presence": self.score_presence,
            "score_schema": self.score_schema,
            "type_str": self.type_str,
        }


@dataclass(frozen=True)
class PropertyRanking:
    """Resolved primary and fallback writer ranking for a single domain property."""

    property_name: str
    state_path: str
    primary: ScoredWriter
    fallbacks: tuple[ScoredWriter, ...]
    candidate_count: int
    observed_writer_count: int
    override_applied: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_count": self.candidate_count,
            "fallbacks": [w.to_dict() for w in self.fallbacks],
            "observed_writer_count": self.observed_writer_count,
            "override_applied": self.override_applied,
            "primary": self.primary.to_dict(),
            "state_path": self.state_path,
        }


@dataclass(frozen=True)
class ResolvedMatrix:
    """Stage 3 output: complete ranked property-to-event fidelity matrix."""

    inputs: ValidatedInputs
    rankings: dict[str, PropertyRanking]
    ignored_properties: tuple[str, ...]
    summary: dict[str, int]
