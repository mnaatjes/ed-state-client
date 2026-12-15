"""Unit tests for Stage 1 gate.py (manifest resolution, sha256 check, local-field stripping)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest
from ed_corpus_miner.gate import has_local_snapshot, validate_inputs
from ed_corpus_miner.models import MinerError


def _setup_staged_repo(tmp_path: Path, *, tamper_sha: bool = False) -> tuple[Path, str]:
    cfg_dir = tmp_path / "tools" / "ed-corpus-miner" / "rules"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "miner_config.toml").write_text(
        "[filter]\n"
        'source_name = "corpus_cache"\n'
        'excluded_topics = ["telemetry.audit", "telemetry.file_delta"]\n'
        "snapshot_trigger_window_sec = 5.0\n",
        encoding="utf-8",
    )

    snap_rel = "snapshots/corpus_cache/2026-12-15T000000Z_v1.1.0_deadbeef.db"
    snap_path = tmp_path / ".local" / "data" / snap_rel
    snap_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(snap_path)
    conn.execute(
        "CREATE TABLE raw_telemetry_events (topic TEXT, timestamp TEXT, payload_json TEXT)"
    )
    conn.commit()
    conn.close()

    real_sha = hashlib.sha256(snap_path.read_bytes()).hexdigest()
    recorded_sha = ("0" * 64) if tamper_sha else real_sha
    snapshot_id = "corpus_cache_20261215T000000Z_deadbeef"

    manifest = {
        "manifest_version": "1.0",
        "active": {"corpus_cache": snapshot_id},
        "snapshots": [
            {
                "snapshot_id": snapshot_id,
                "source": "corpus_cache",
                "adapter": "sqlite_backup",
                "format": "sqlite",
                "sha256": recorded_sha,
                "row_count": 0,
                "producer_versions": ["1.1.0"],
                "min_timestamp_utc": "2026-12-14T00:00:00+00:00",
                "max_timestamp_utc": "2026-12-14T01:00:00+00:00",
                # Local-only fields that must never be propagated into SnapshotEvidence
                "origin_uri": "/home/secret/private/corpus_cache.db",
                "pulled_at_utc": "2026-12-15T00:00:00Z",
                "relative_path": snap_rel,
                "size_bytes": snap_path.stat().st_size,
                "etag": "local-etag",
            }
        ],
    }
    (tmp_path / ".local" / "data" / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    return tmp_path, snapshot_id


def test_validate_inputs_resolves_active_and_strips_local_fields(tmp_path: Path) -> None:
    repo, sid = _setup_staged_repo(tmp_path)
    manifest = validate_inputs(repo_root=repo)

    assert manifest.evidence.snapshot_id == sid
    assert manifest.evidence.source == "corpus_cache"
    assert manifest.evidence.producer_versions == ("1.1.0",)
    assert manifest.snapshot_path.is_file()
    assert len(manifest.config.config_sha256) == 64

    ev_dict = manifest.evidence.to_dict()
    assert set(ev_dict.keys()) == {
        "adapter",
        "format",
        "max_timestamp_utc",
        "min_timestamp_utc",
        "producer_versions",
        "row_count",
        "sha256",
        "snapshot_id",
        "source",
    }
    for forbidden in ("origin_uri", "pulled_at_utc", "relative_path", "size_bytes", "etag"):
        assert forbidden not in ev_dict

    assert has_local_snapshot(repo, sid) is True
    assert has_local_snapshot(repo, "nonexistent") is False


def test_validate_inputs_rejects_sha256_mismatch(tmp_path: Path) -> None:
    repo, _sid = _setup_staged_repo(tmp_path, tamper_sha=True)
    with pytest.raises(MinerError, match="SHA-256 mismatch"):
        validate_inputs(repo_root=repo)


def test_validate_inputs_rejects_unknown_snapshot_id(tmp_path: Path) -> None:
    repo, _sid = _setup_staged_repo(tmp_path)
    with pytest.raises(MinerError, match="not found"):
        validate_inputs(repo_root=repo, snapshot_id="corpus_cache_does_not_exist")
