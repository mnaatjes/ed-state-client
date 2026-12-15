"""Unit tests for Phase 1 SqliteBackupAdapter (INV-STG-03)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from ed_data_sync.adapters.sqlite_backup import SqliteBackupAdapter
from ed_data_sync.models import SourceSpec, StagingError


def _create_sample_wal_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE raw_telemetry_events (
            id INTEGER PRIMARY KEY,
            timestamp TEXT NOT NULL,
            producer_version TEXT,
            payload_json TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO raw_telemetry_events VALUES (1, '2026-12-14T01:00:00Z', '1.1.0', '{}')"
    )
    conn.execute(
        "INSERT INTO raw_telemetry_events VALUES (2, '2026-12-15T02:30:00Z', '1.1.0', '{}')"
    )
    conn.commit()
    conn.close()


def test_sqlite_backup_adapter_copies_wal_db_and_extracts_metadata(tmp_path: Path) -> None:
    origin = tmp_path / "origin.db"
    dest = tmp_path / "staged.tmp"
    _create_sample_wal_db(origin)

    spec = SourceSpec(
        name="corpus_cache",
        description="test",
        adapter="sqlite_backup",
        format="sqlite",
        default_origin=str(origin),
        required_tables=("raw_telemetry_events",),
        primary_table="raw_telemetry_events",
        timestamp_column="timestamp",
        version_column="producer_version",
        min_producer_version="1.1.0",
    )

    meta = SqliteBackupAdapter().acquire(spec, str(origin), dest)
    assert dest.exists()
    assert meta.row_count == 2
    assert meta.producer_versions == ("1.1.0",)
    assert meta.min_timestamp_utc == "2026-12-14T01:00:00Z"
    assert meta.max_timestamp_utc == "2026-12-15T02:30:00Z"


def test_sqlite_backup_adapter_fails_on_missing_required_table(tmp_path: Path) -> None:
    origin = tmp_path / "empty.db"
    sqlite3.connect(str(origin)).close()
    dest = tmp_path / "staged.tmp"

    spec = SourceSpec(
        name="corpus_cache",
        description="test",
        adapter="sqlite_backup",
        format="sqlite",
        default_origin=str(origin),
        required_tables=("raw_telemetry_events",),
    )

    with pytest.raises(StagingError, match="missing required table"):
        SqliteBackupAdapter().acquire(spec, str(origin), dest)
