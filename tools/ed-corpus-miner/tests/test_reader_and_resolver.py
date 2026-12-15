"""Unit tests for Stage 2 corpus_reader.py and Stage 3 profile_resolver.py."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from ed_corpus_miner.extractors.corpus_reader import extract_corpus
from ed_corpus_miner.gate import validate_inputs
from ed_corpus_miner.resolvers.profile_resolver import resolve_profile


def _build_fixture_repo(tmp_path: Path) -> Path:
    cfg_dir = tmp_path / "tools" / "ed-corpus-miner" / "rules"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "miner_config.toml").write_text(
        "[filter]\n"
        'source_name = "corpus_cache"\n'
        'excluded_topics = ["telemetry.audit", "telemetry.file_delta"]\n'
        "snapshot_trigger_window_sec = 5.0\n",
        encoding="utf-8",
    )

    snap_rel = "snapshots/corpus_cache/test_snap.db"
    snap_path = tmp_path / ".local" / "data" / snap_rel
    snap_path.parent.mkdir(parents=True)

    rows = [
        # Excluded control-plane rows
        ("telemetry.audit", "2026-12-14T00:00:00+00:00", '{"event":"Audit"}'),
        ("telemetry.file_delta", "2026-12-14T00:00:01+00:00", '{"event":"Delta"}'),
        # Malformed JSON row
        ("telemetry.journal", "2026-12-14T00:00:02+00:00", "{not valid json"),
        # Journal event 1 (t=0s) with sensitive commander string that must NOT be retained
        (
            "telemetry.journal",
            "2026-12-14T01:00:00+00:00",
            json.dumps(
                {
                    "event": "FSDJump",
                    "StarSystem": "SecretPrivateSystem",
                    "FuelUsed": 3.5,
                    "OptionalNull": None,
                }
            ),
        ),
        # Journal stub for NavRoute (t=1s) -> must NOT collide with snapshot NavRoute
        (
            "telemetry.journal",
            "2026-12-14T01:00:01+00:00",
            json.dumps({"event": "NavRoute"}),
        ),
        # Snapshot within 5s window (t=2s) -> should link NavRoute -> NavRoute
        (
            "telemetry.snapshot",
            "2026-12-14T01:00:02+00:00",
            json.dumps({"event": "NavRoute", "Route": []}),
        ),
        # Status frame 1 (t=10s): Flags bits 0 and 2 (5), Flags2 bit 1 (2)
        (
            "telemetry.status",
            "2026-12-14T01:00:10+00:00",
            json.dumps({"event": "Status", "Flags": 5, "Flags2": 2}),
        ),
        # Status frame 2 (t=20s): Flags bits 0, 2, 4 (21), Flags2 bits 1, 3, 21 (2097162)
        (
            "telemetry.status",
            "2026-12-14T01:00:20+00:00",
            json.dumps({"event": "Status", "Flags": 21, "Flags2": 2097162}),
        ),
        # Journal event 2 (t=3600s -> 1.0 hour span)
        (
            "telemetry.journal",
            "2026-12-14T02:00:00+00:00",
            json.dumps({"event": "FSDJump", "StarSystem": "AnotherSystem"}),
        ),
        # Snapshot outside 5s window (t=3610s, dt=10s) -> must NOT count as trigger
        (
            "telemetry.snapshot",
            "2026-12-14T02:00:10+00:00",
            json.dumps({"event": "Cargo", "Inventory": []}),
        ),
    ]

    conn = sqlite3.connect(snap_path)
    conn.execute(
        "CREATE TABLE raw_telemetry_events (topic TEXT, timestamp TEXT, payload_json TEXT)"
    )
    conn.executemany(
        "INSERT INTO raw_telemetry_events (topic, timestamp, payload_json) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()

    snap_sha = hashlib.sha256(snap_path.read_bytes()).hexdigest()
    manifest = {
        "manifest_version": "1.0",
        "active": {"corpus_cache": "corpus_cache_test_snap"},
        "snapshots": [
            {
                "snapshot_id": "corpus_cache_test_snap",
                "source": "corpus_cache",
                "adapter": "sqlite_backup",
                "format": "sqlite",
                "sha256": snap_sha,
                "row_count": len(rows),
                "producer_versions": ["1.1.0"],
                "min_timestamp_utc": "2026-12-14T00:00:00+00:00",
                "max_timestamp_utc": "2026-12-14T02:00:10+00:00",
                "relative_path": snap_rel,
            }
        ],
    }
    (tmp_path / ".local" / "data" / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return tmp_path


def test_extract_and_resolve_empirical_statistics(tmp_path: Path) -> None:
    repo = _build_fixture_repo(tmp_path)
    manifest = validate_inputs(repo_root=repo)
    extracted = extract_corpus(manifest)
    resolved = resolve_profile(extracted)

    assert resolved.summary["total_rows_scanned"] == 10
    assert resolved.summary["excluded_control_rows"] == 2
    assert resolved.summary["malformed_rows"] == 1
    assert resolved.summary["mined_rows"] == 7
    assert resolved.summary["journal_rows"] == 3
    assert resolved.summary["status_rows"] == 2
    assert resolved.summary["snapshot_rows"] == 2
    assert resolved.summary["distinct_snapshots"] == 2

    # Field presence rates: FuelUsed present in 1/2 FSDJump events; OptionalNull excluded
    fsd = resolved.event_stats["FSDJump"]
    assert fsd.count == 2
    assert fsd.median_interval_sec == 3600.0
    assert fsd.field_presence_rates["StarSystem"] == 1.0
    assert fsd.field_presence_rates["FuelUsed"] == 0.5
    assert "OptionalNull" not in fsd.field_presence_rates

    # Dual-topic NavRoute must NOT collide between event_stats (journal) and snapshot_stats
    assert resolved.event_stats["NavRoute"].count == 1
    assert "Route" not in resolved.event_stats["NavRoute"].field_presence_rates
    assert resolved.snapshot_stats["NavRoute"].count == 1
    assert resolved.snapshot_stats["NavRoute"].field_presence_rates["Route"] == 1.0

    # Transitions & snapshot triggers
    assert resolved.transition_pairs == {
        "FSDJump -> NavRoute": 1,
        "NavRoute -> FSDJump": 1,
    }
    assert resolved.snapshot_triggers == {"NavRoute -> NavRoute": 1}

    # StatusFlags co-occurrence: bit 0 (2), bit 2 (2), bit 4 (1); pairs 0:2 (2), 0:4 (1), 2:4 (1)
    assert resolved.status_flags_cooccurrence.bit_counts == {"0": 2, "2": 2, "4": 1}
    assert resolved.status_flags_cooccurrence.pair_counts == {"0:2": 2, "0:4": 1, "2:4": 1}

    # StatusFlags2 co-occurrence includes bit 21 (> 20-bit old width)
    assert resolved.status_flags2_cooccurrence.bit_counts == {"1": 2, "3": 1, "21": 1}
    assert resolved.status_flags2_cooccurrence.pair_counts == {"1:21": 1, "1:3": 1, "3:21": 1}

    # Anonymization: sensitive values never appear in resolved samples
    for sample in extracted.samples:
        assert "SecretPrivateSystem" not in sample.present_fields
