"""End-to-end tests for StagingController: gitignore gate, chmod 444, verify, select, prune."""

from __future__ import annotations

import os
import sqlite3
import subprocess
from pathlib import Path

import pytest
from ed_data_sync.controller import StagingController
from ed_data_sync.manifest import is_readonly_0444
from ed_data_sync.models import StagingError


def _init_temp_repo(repo_root: Path, *, include_gitignore: bool) -> tuple[Path, Path]:
    subprocess.run(["git", "init", "-b", "main"], cwd=repo_root, check=True, capture_output=True)
    if include_gitignore:
        (repo_root / ".gitignore").write_text(".local/\n", encoding="utf-8")

    origin_db = repo_root / "external_origin.db"
    conn = sqlite3.connect(str(origin_db))
    conn.execute(
        """
        CREATE TABLE raw_telemetry_events (
            id INTEGER PRIMARY KEY,
            timestamp TEXT NOT NULL,
            producer_version TEXT
        )
        """
    )
    conn.execute("INSERT INTO raw_telemetry_events VALUES (1, '2026-12-15T01:00:00Z', '1.1.0')")
    conn.commit()
    conn.close()

    sources_toml = repo_root / "sources.toml"
    sources_toml.write_text(
        f"""
[staging]
data_root = ".local/data"
manifest_path = ".local/data/manifest.json"
default_retention_count = 1

[sources.corpus_cache]
description = "Sample"
adapter = "sqlite_backup"
format = "sqlite"
default_origin = "{origin_db.as_posix()}"
required_tables = ["raw_telemetry_events"]
primary_table = "raw_telemetry_events"
timestamp_column = "timestamp"
version_column = "producer_version"
min_producer_version = "1.1.0"
enabled = true
""",
        encoding="utf-8",
    )
    return sources_toml, origin_db


def test_controller_fails_fast_when_local_not_gitignored(tmp_path: Path) -> None:
    sources_toml, _ = _init_temp_repo(tmp_path, include_gitignore=False)
    ctrl = StagingController(repo_root=tmp_path, sources_path=sources_toml)

    with pytest.raises(StagingError, match="INV-STG-01"):
        ctrl.pull(source_name="corpus_cache")


def test_controller_pull_verify_orphan_detection_select_and_prune(tmp_path: Path) -> None:
    sources_toml, origin_db = _init_temp_repo(tmp_path, include_gitignore=True)
    ctrl = StagingController(repo_root=tmp_path, sources_path=sources_toml)

    rec1 = ctrl.pull(source_name="corpus_cache")
    snap1_path = ctrl.data_root / rec1.relative_path
    assert snap1_path.exists()
    assert is_readonly_0444(snap1_path)
    assert rec1.row_count == 1
    assert ctrl.verify() == []

    # Mutate origin so second pull produces a distinct sha256 & snapshot_id
    conn = sqlite3.connect(str(origin_db))
    conn.execute("INSERT INTO raw_telemetry_events VALUES (2, '2026-12-15T02:00:00Z', '1.1.0')")
    conn.commit()
    conn.close()

    rec2 = ctrl.pull(source_name="corpus_cache")
    assert rec2.snapshot_id != rec1.snapshot_id
    assert rec2.row_count == 2
    assert ctrl.verify() == []

    # Pin historical snapshot rec1 as active
    selected = ctrl.select_snapshot(rec1.snapshot_id)
    assert selected.snapshot_id == rec1.snapshot_id

    # Orphan file detection (INV-TOP-02)
    orphan = ctrl.data_root / "snapshots" / "corpus_cache" / "rogue.db"
    orphan.write_bytes(b"rogue")
    errs = ctrl.verify()
    assert any("Orphan unregistered snapshot" in e for e in errs)
    orphan.unlink()
    assert ctrl.verify() == []

    # Prune with keep=1 keeps BOTH active (rec1) and newest (rec2), so switch active to rec2 first
    ctrl.select_snapshot(rec2.snapshot_id)
    removed = ctrl.prune(keep=1)
    assert [r.snapshot_id for r in removed] == [rec1.snapshot_id]
    assert not snap1_path.exists()
    assert ctrl.verify() == []

    # Cleanup chmod so pytest tmp_path teardown succeeds cleanly
    snap2_path = ctrl.data_root / rec2.relative_path
    os.chmod(snap2_path, 0o644)
