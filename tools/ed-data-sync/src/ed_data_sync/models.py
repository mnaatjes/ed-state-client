"""Core immutable data models for ed-data-sync (RFC 0003 / SDD 0001)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class StagingError(RuntimeError):
    """Raised when a staging gate, adapter acquisition, or verification invariant fails."""


@dataclass(frozen=True, slots=True)
class StagingConfig:
    """Global staging layout and retention configuration from sources.toml."""

    data_root: str
    manifest_path: str
    default_retention_count: int


@dataclass(frozen=True, slots=True)
class SourceSpec:
    """Declarative specification for one external empirical data source."""

    name: str
    description: str
    adapter: str
    format: str
    default_origin: str
    origin_env_var: str | None = None
    required_tables: tuple[str, ...] = ()
    primary_table: str | None = None
    timestamp_column: str | None = None
    version_column: str | None = None
    min_producer_version: str | None = None
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class AdapterMetadata:
    """Metadata returned by an AcquisitionAdapter after staging into a temp file."""

    row_count: int | None
    producer_versions: tuple[str, ...]
    min_timestamp_utc: str | None
    max_timestamp_utc: str | None
    etag: str | None = None


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    """Canonical 14-field provenance record stored in .local/data/manifest.json."""

    snapshot_id: str
    source: str
    adapter: str
    format: str
    sha256: str
    row_count: int | None
    producer_versions: tuple[str, ...]
    min_timestamp_utc: str | None
    max_timestamp_utc: str | None
    size_bytes: int
    origin_uri: str
    relative_path: str
    pulled_at_utc: str
    etag: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": self.adapter,
            "etag": self.etag,
            "format": self.format,
            "max_timestamp_utc": self.max_timestamp_utc,
            "min_timestamp_utc": self.min_timestamp_utc,
            "origin_uri": self.origin_uri,
            "producer_versions": list(self.producer_versions),
            "pulled_at_utc": self.pulled_at_utc,
            "relative_path": self.relative_path,
            "row_count": self.row_count,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "snapshot_id": self.snapshot_id,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SnapshotRecord:
        return cls(
            snapshot_id=str(raw["snapshot_id"]),
            source=str(raw["source"]),
            adapter=str(raw["adapter"]),
            format=str(raw["format"]),
            sha256=str(raw["sha256"]),
            row_count=int(raw["row_count"]) if raw.get("row_count") is not None else None,
            producer_versions=tuple(str(v) for v in raw.get("producer_versions", [])),
            min_timestamp_utc=(
                str(raw["min_timestamp_utc"]) if raw.get("min_timestamp_utc") is not None else None
            ),
            max_timestamp_utc=(
                str(raw["max_timestamp_utc"]) if raw.get("max_timestamp_utc") is not None else None
            ),
            size_bytes=int(raw["size_bytes"]),
            origin_uri=str(raw["origin_uri"]),
            relative_path=str(raw["relative_path"]),
            pulled_at_utc=str(raw["pulled_at_utc"]),
            etag=str(raw["etag"]) if raw.get("etag") is not None else None,
        )


@dataclass(frozen=True, slots=True)
class Manifest:
    """Central provenance registry stored at .local/data/manifest.json."""

    manifest_version: str
    active: dict[str, str]
    snapshots: tuple[SnapshotRecord, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "active": dict(sorted(self.active.items())),
            "manifest_version": self.manifest_version,
            "snapshots": [snap.to_dict() for snap in self.snapshots],
        }

    @classmethod
    def empty(cls) -> Manifest:
        return cls(manifest_version="1.0", active={}, snapshots=())

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Manifest:
        active_raw = raw.get("active", {})
        snaps_raw = raw.get("snapshots", [])
        return cls(
            manifest_version=str(raw.get("manifest_version", "1.0")),
            active={str(k): str(v) for k, v in active_raw.items()},
            snapshots=tuple(SnapshotRecord.from_dict(item) for item in snaps_raw),
        )
