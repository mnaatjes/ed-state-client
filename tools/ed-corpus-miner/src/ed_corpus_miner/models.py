"""Immutable intermediate representations (IRs) for Pipeline 2 (SDD 0003)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MinerError(RuntimeError):
    """Raised when Stage 1–4 validation, extraction, or synthesis fails."""


@dataclass(frozen=True)
class SnapshotEvidence:
    """Strictly the 9 deterministic RFC 0003 §4.1 fields propagated into derived JSON."""

    snapshot_id: str
    source: str
    adapter: str
    format: str
    sha256: str
    row_count: int
    producer_versions: tuple[str, ...]
    min_timestamp_utc: str | None
    max_timestamp_utc: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": self.adapter,
            "format": self.format,
            "max_timestamp_utc": self.max_timestamp_utc,
            "min_timestamp_utc": self.min_timestamp_utc,
            "producer_versions": list(self.producer_versions),
            "row_count": self.row_count,
            "sha256": self.sha256,
            "snapshot_id": self.snapshot_id,
            "source": self.source,
        }


@dataclass(frozen=True)
class MinerConfig:
    """Declarative Class-2 configuration loaded from rules/miner_config.toml."""

    source_name: str
    excluded_topics: tuple[str, ...]
    snapshot_trigger_window_sec: float
    config_sha256: str
    config_rel_path: str


@dataclass(frozen=True)
class ValidatedInputManifest:
    """Stage 1 output: verified snapshot path, deterministic evidence, and config."""

    evidence: SnapshotEvidence
    snapshot_path: Path
    config: MinerConfig


@dataclass(frozen=True)
class RawEventSample:
    """Lightweight anonymized metadata extracted from one raw_telemetry_events row."""

    topic: str
    event_name: str
    timestamp_sec: float
    present_fields: tuple[str, ...]
    flags_int: int | None
    flags2_int: int | None


@dataclass(frozen=True)
class ExtractedCorpus:
    """Stage 2 output: anonymized samples and scan counters (zero raw payloads)."""

    manifest: ValidatedInputManifest
    samples: tuple[RawEventSample, ...]
    total_rows_scanned: int
    excluded_control_rows: int
    malformed_rows: int


@dataclass(frozen=True)
class EventStat:
    """Deterministic empirical statistics for a single event type."""

    event_name: str
    count: int
    cadence_per_hour: float
    median_interval_sec: float | None
    field_presence_rates: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "cadence_per_hour": self.cadence_per_hour,
            "count": self.count,
            "field_presence_rates": dict(sorted(self.field_presence_rates.items())),
            "median_interval_sec": self.median_interval_sec,
        }


@dataclass(frozen=True)
class BitCooccurrence:
    """Observed bit activation and pairwise co-occurrence counts across Status frames."""

    bit_counts: dict[str, int]
    pair_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "bit_counts": dict(sorted(self.bit_counts.items(), key=lambda kv: int(kv[0]))),
            "pair_counts": dict(sorted(self.pair_counts.items())),
        }


@dataclass(frozen=True)
class ResolvedProfile:
    """Stage 3 output: complete anonymized empirical profile ready for Stage 4 synthesis."""

    manifest: ValidatedInputManifest
    event_stats: dict[str, EventStat]
    snapshot_stats: dict[str, EventStat]
    transition_pairs: dict[str, int]
    snapshot_triggers: dict[str, int]
    status_flags_cooccurrence: BitCooccurrence
    status_flags2_cooccurrence: BitCooccurrence
    summary: dict[str, int | float]
