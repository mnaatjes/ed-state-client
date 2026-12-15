"""Unit tests for Stage 1 gate.py (version lock, fingerprinting, TOML spec validation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ed_mutex_resolver.gate import validate_inputs
from ed_mutex_resolver.models import MutexError


def _setup_mutex_repo(
    tmp_path: Path,
    *,
    catalog_ver: str = "0.2.1",
    specs_toml: str | None = None,
    pair_counts_f1: dict[str, int] | None = None,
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
            "status_flags": [
                {"bit_index": 0, "name": "DOCKED", "value": 1},
                {"bit_index": 1, "name": "LANDED", "value": 2},
                {"bit_index": 4, "name": "SUPERCRUISE", "value": 16},
                {"bit_index": 17, "name": "FSD_CHARGING", "value": 131072},
                {"bit_index": 30, "name": "FSD_JUMP", "value": 1073741824},
            ],
            "status_flags2": [
                {"bit_index": 8, "name": "COLD", "value": 256},
                {"bit_index": 9, "name": "HEAT", "value": 512},
            ],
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
                "sha256": "b" * 64,
                "snapshot_id": "corpus_cache_mutex_test",
                "source": "corpus_cache",
            }
        },
        "payload": {
            "status_flags_cooccurrence": {
                "bit_counts": {"0": 10, "4": 20, "17": 5, "30": 5},
                "pair_counts": (pair_counts_f1 if pair_counts_f1 is not None else {"17:30": 5}),
            },
            "status_flags2_cooccurrence": {
                "bit_counts": {"8": 3, "21": 12},
                "pair_counts": {},
            },
        },
    }
    (ep_dir / "empirical_profile.json").write_text(
        json.dumps(empirical_profile, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    rules_dir = tmp_path / "tools" / "ed-mutex-resolver" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "mutex_specs.toml").write_text(
        specs_toml
        if specs_toml is not None
        else (
            "[groups.flight_regime]\n"
            'bitmask = "StatusFlags"\n'
            'description = "Docked vs Landed vs Supercruise"\n'
            'flags = ["DOCKED", "LANDED", "SUPERCRUISE"]\n\n'
            "[groups.thermal]\n"
            'bitmask = "StatusFlags2"\n'
            'description = "Cold vs Heat"\n'
            'flags = ["COLD", "HEAT"]\n'
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_gate_validates_version_lock_and_specs(tmp_path: Path) -> None:
    repo = _setup_mutex_repo(tmp_path)
    inputs = validate_inputs(repo_root=repo)

    assert inputs.ed_models_version == "0.2.1"
    assert len(inputs.specs) == 2
    assert len(inputs.input_fingerprints) == 3
    assert inputs.source_evidence["corpus_cache"]["snapshot_id"] == "corpus_cache_mutex_test"


def test_gate_rejects_version_skew_and_invalid_bitmask(tmp_path: Path) -> None:
    repo_skew = _setup_mutex_repo(tmp_path / "skew", catalog_ver="9.9.9")
    with pytest.raises(MutexError, match="Version skew"):
        validate_inputs(repo_root=repo_skew)

    repo_bad_bm = _setup_mutex_repo(
        tmp_path / "bm",
        specs_toml='[groups.bad]\nbitmask = "StatusFlags99"\nflags = ["A", "B"]\n',
    )
    with pytest.raises(MutexError, match="invalid bitmask"):
        validate_inputs(repo_root=repo_bad_bm)
