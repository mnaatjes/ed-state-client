"""Unit tests for Stage 1 gate.py (version lock, fingerprinting, source_evidence propagation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ed_fidelity_matrix.gate import validate_inputs
from ed_fidelity_matrix.models import FidelityError


def _setup_layer1_repo(
    tmp_path: Path,
    *,
    catalog_ver: str = "0.2.1",
    overrides_toml: str | None = None,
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
            "property_writers": {
                "event": [
                    {
                        "model_name": "FSDJump",
                        "category": "journal_event",
                        "type_str": "str",
                        "is_nullable": False,
                        "has_default": False,
                    }
                ],
                "StarSystem": [
                    {
                        "model_name": "FSDJump",
                        "category": "journal_event",
                        "type_str": "str",
                        "is_nullable": False,
                        "has_default": False,
                    },
                    {
                        "model_name": "Location",
                        "category": "journal_event",
                        "type_str": "str | None",
                        "is_nullable": True,
                        "has_default": True,
                    },
                ],
                "Route": [
                    {
                        "model_name": "NavRoute",
                        "category": "snapshot_model",
                        "type_str": "list[Any]",
                        "is_nullable": False,
                        "has_default": False,
                    }
                ],
                "Flags": [
                    {
                        "model_name": "StatusTelemetry",
                        "category": "status_telemetry",
                        "type_str": "int",
                        "is_nullable": False,
                        "has_default": False,
                    }
                ],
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
                "sha256": "a" * 64,
                "snapshot_id": "corpus_cache_test",
                "source": "corpus_cache",
            }
        },
        "payload": {
            "event_stats": {
                "FSDJump": {
                    "count": 10,
                    "cadence_per_hour": 5.0,
                    "median_interval_sec": 600.0,
                    "field_presence_rates": {"StarSystem": 1.0, "event": 1.0},
                },
                "Status": {
                    "count": 1000,
                    "cadence_per_hour": 60.0,
                    "median_interval_sec": 4.0,
                    "field_presence_rates": {"Flags": 1.0},
                },
            },
            "snapshot_stats": {
                "NavRoute": {
                    "count": 3,
                    "cadence_per_hour": 1.0,
                    "median_interval_sec": 600.0,
                    "field_presence_rates": {"Route": 1.0},
                }
            },
        },
    }
    (ep_dir / "empirical_profile.json").write_text(
        json.dumps(empirical_profile, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    rules_dir = tmp_path / "tools" / "ed-fidelity-matrix" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "overrides.toml").write_text(
        overrides_toml
        if overrides_toml is not None
        else (
            '[ignored_properties]\nnames = ["event", "timestamp"]\n\n'
            "[primary_overrides]\n\n"
            '[mapped_state_paths]\nStarSystem = "location.star_system"\n'
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_gate_validates_version_lock_and_propagates_evidence(tmp_path: Path) -> None:
    repo = _setup_layer1_repo(tmp_path)
    inputs = validate_inputs(repo_root=repo)

    assert inputs.ed_models_version == "0.2.1"
    assert inputs.telemetry_producer_versions == ("1.1.0",)
    assert len(inputs.input_fingerprints) == 3
    assert inputs.source_evidence["corpus_cache"]["snapshot_id"] == "corpus_cache_test"
    assert inputs.rules.mapped_state_paths == {"StarSystem": "location.star_system"}


def test_gate_rejects_ed_models_version_skew(tmp_path: Path) -> None:
    repo = _setup_layer1_repo(tmp_path, catalog_ver="0.9.9")
    with pytest.raises(FidelityError, match="Version skew"):
        validate_inputs(repo_root=repo)
