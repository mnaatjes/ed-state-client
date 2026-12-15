"""Unit tests for Stage 1 gate.py (version lock, fingerprinting, rules parsing)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ed_hydration_mapper.gate import validate_inputs
from ed_hydration_mapper.models import HydrationError


def _setup_hydration_repo(
    tmp_path: Path,
    *,
    catalog_ver: str = "0.2.1",
    rules_toml: str | None = None,
) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text(
        "[tool.uv.sources.ed-models]\n"
        'git = "https://example.invalid/ed-models.git"\n'
        'rev = "v0.2.1"\n',
        encoding="utf-8",
    )

    sc_dir = tmp_path / "data" / "derived" / "ed_schema_catalog"
    sc_dir.mkdir(parents=True)
    schema_catalog = {
        "schema_version": "1.0",
        "pipeline_name": "ed_schema_catalog",
        "upstream_versions": {"ed-models": catalog_ver},
        "input_fingerprints": {},
        "source_evidence": {},
        "payload": {
            "models": {
                "Status": {"category": "snapshot_model"},
                "Cargo": {"category": "snapshot_model"},
                "Market": {"category": "snapshot_model"},
                "LoadGame": {"category": "journal_event"},
                "Docked": {"category": "journal_event"},
                "Undocked": {"category": "journal_event"},
                "Music": {"category": "journal_event"},
            }
        },
    }
    (sc_dir / "schema_catalog.json").write_text(
        json.dumps(schema_catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    ep_dir = tmp_path / "data" / "derived" / "ed_corpus_miner"
    ep_dir.mkdir(parents=True)
    empirical_profile = {
        "schema_version": "1.0",
        "pipeline_name": "ed_corpus_miner",
        "upstream_versions": {"telemetry_producer": ["1.1.0"]},
        "input_fingerprints": {},
        "source_evidence": {
            "corpus_cache": {
                "adapter": "sqlite_backup",
                "format": "sqlite",
                "max_timestamp_utc": "2026-12-14T22:00:00+00:00",
                "min_timestamp_utc": "2026-12-14T02:00:00+00:00",
                "producer_versions": ["1.1.0"],
                "row_count": 100,
                "sha256": "c" * 64,
                "snapshot_id": "corpus_cache_hydration_test",
                "source": "corpus_cache",
            }
        },
        "payload": {
            "event_stats": {"Status": {"count": 500}},
            "snapshot_stats": {"Cargo": {"count": 5}},
            "snapshot_triggers": {"Cargo -> Cargo": 3, "Music -> Cargo": 2},
        },
    }
    (ep_dir / "empirical_profile.json").write_text(
        json.dumps(empirical_profile, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    rules_dir = tmp_path / "tools" / "ed-hydration-mapper" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "hydration_rules.toml").write_text(
        rules_toml
        if rules_toml is not None
        else (
            '[state_slices]\nnames = ["status", "cargo", "market"]\n\n'
            "[snapshots.Status]\n"
            'companion_file = "Status.json"\n'
            'target_slice = "status"\n'
            "hydration_priority = 10\n"
            'trigger_events = ["LoadGame"]\n\n'
            "[snapshots.Cargo]\n"
            'companion_file = "Cargo.json"\n'
            'target_slice = "cargo"\n'
            "hydration_priority = 20\n"
            'trigger_events = ["Cargo"]\n\n'
            "[lifecycle_resets.Undocked]\n"
            'clears_slices = ["market"]\n'
            'rationale = "Leaving station clears market cache."\n'
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_gate_validates_version_lock_and_rules(tmp_path: Path) -> None:
    repo = _setup_hydration_repo(tmp_path)
    inputs = validate_inputs(repo_root=repo)

    assert inputs.ed_models_version == "0.2.1"
    assert len(inputs.input_fingerprints) == 3
    assert inputs.source_evidence["corpus_cache"]["snapshot_id"] == "corpus_cache_hydration_test"
    assert len(inputs.rules.snapshots) == 2
    assert len(inputs.rules.lifecycle_resets) == 1


def test_gate_rejects_version_skew(tmp_path: Path) -> None:
    repo = _setup_hydration_repo(tmp_path, catalog_ver="9.9.9")
    with pytest.raises(HydrationError, match="Version skew"):
        validate_inputs(repo_root=repo)
