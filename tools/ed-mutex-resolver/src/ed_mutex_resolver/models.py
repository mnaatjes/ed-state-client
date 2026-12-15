"""Immutable intermediate representations (IRs) for Pipeline 4 (SDD 0005)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class MutexError(RuntimeError):
    """Raised when Stage 1–4 validation, contradiction checking, or synthesis fails."""


@dataclass(frozen=True)
class MutexGroupSpec:
    """Declarative Class-2 mutex group specification from rules/mutex_specs.toml."""

    name: str
    bitmask: str
    description: str
    flags: tuple[str, ...]


@dataclass(frozen=True)
class ValidatedInputs:
    """Stage 1 output: verified Layer 1 payloads, fingerprints, evidence, and specs."""

    ed_models_version: str
    telemetry_producer_versions: tuple[str, ...]
    input_fingerprints: dict[str, str]
    source_evidence: dict[str, Any]
    schema_payload: dict[str, Any]
    empirical_payload: dict[str, Any]
    specs: tuple[MutexGroupSpec, ...]


@dataclass(frozen=True)
class FlagBitInfo:
    """One named bit definition from schema_catalog.json."""

    bit_index: int
    name: str
    value: int


@dataclass(frozen=True)
class EmpiricalBitStats:
    """Empirical bit activation and pairwise co-occurrence counts for one bitmask."""

    bit_counts: dict[int, int]
    pair_counts: dict[tuple[int, int], int]


@dataclass(frozen=True)
class ExtractedFlags:
    """Stage 2 output: normalized bit inventories and empirical co-occurrence maps."""

    inputs: ValidatedInputs
    status_flags: dict[str, FlagBitInfo]
    status_flags2: dict[str, FlagBitInfo]
    empirical_flags: EmpiricalBitStats
    empirical_flags2: EmpiricalBitStats


@dataclass(frozen=True)
class ResolvedMutexGroup:
    """Validated mutex group with computed bitmask and per-flag peer-clearing masks."""

    name: str
    bitmask: str
    description: str
    flags: tuple[str, ...]
    bit_indices: tuple[int, ...]
    group_mask: int
    clear_masks: dict[str, int]
    observed_member_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "bit_indices": list(self.bit_indices),
            "bitmask": self.bitmask,
            "clear_masks": dict(sorted(self.clear_masks.items())),
            "description": self.description,
            "flags": list(self.flags),
            "group_mask": self.group_mask,
            "name": self.name,
            "observed_member_count": self.observed_member_count,
        }


@dataclass(frozen=True)
class CandidateMutexPair:
    """Observed pair of flags that never co-occurred in empirical gameplay (HITL advisory)."""

    bitmask: str
    flag_a: str
    bit_a: int
    count_a: int
    flag_b: str
    bit_b: int
    count_b: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "bit_a": self.bit_a,
            "bit_b": self.bit_b,
            "bitmask": self.bitmask,
            "count_a": self.count_a,
            "count_b": self.count_b,
            "flag_a": self.flag_a,
            "flag_b": self.flag_b,
        }


@dataclass(frozen=True)
class UnmappedObservedBit:
    """Observed bit index in empirical telemetry missing from ed-models schema."""

    bitmask: str
    bit_index: int
    value: int
    observed_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "bit_index": self.bit_index,
            "bitmask": self.bitmask,
            "observed_count": self.observed_count,
            "value": self.value,
        }


@dataclass(frozen=True)
class ResolvedMutexMatrix:
    """Stage 3 output: validated mutex groups, clearing maps, candidates, and unmapped bits."""

    inputs: ValidatedInputs
    groups: tuple[ResolvedMutexGroup, ...]
    status_flags_clear_masks: dict[str, int]
    status_flags2_clear_masks: dict[str, int]
    candidate_pairs: tuple[CandidateMutexPair, ...]
    unmapped_observed_bits: tuple[UnmappedObservedBit, ...]
    summary: dict[str, int]
