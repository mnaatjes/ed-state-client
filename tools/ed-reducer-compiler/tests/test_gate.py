"""Unit tests for Stage 1 gate.py (version lock, YAML hygiene INV-RED-05, fingerprinting)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ed_reducer_compiler.gate import validate_inputs
from ed_reducer_compiler.models import ReducerCompileError


def _setup_compiler_repo(
    tmp_path: Path,
    *,
    catalog_ver: str = "0.2.1",
    yaml_filename: str = "demo.yaml",
    yaml_content: str | None = None,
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
                "FSDJump": {
                    "module": "ed_models.core.domain.events.travel.fsd_jump",
                    "fields": [{"name": "StarSystem"}, {"name": "SystemAddress"}],
                },
                "Undocked": {
                    "module": "ed_models.core.domain.events.travel.undocked",
                    "fields": [{"name": "StationName"}],
                },
            }
        },
    }
    (sc_dir / "schema_catalog.json").write_text(
        json.dumps(schema_catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    hm_dir = tmp_path / "data" / "derived" / "ed_hydration_mapper"
    hm_dir.mkdir(parents=True)
    hydration_map = {
        "schema_version": "1.0",
        "pipeline_name": "ed_hydration_mapper",
        "upstream_versions": {"ed-models": catalog_ver, "telemetry_producer": ["1.1.0"]},
        "input_fingerprints": {},
        "source_evidence": {"corpus_cache": {"snapshot_id": "test_snap"}},
        "payload": {"lifecycle_resets": {"Undocked": {"clears_slices": ["station_context"]}}},
    }
    (hm_dir / "snapshot_hydration_map.json").write_text(
        json.dumps(hydration_map, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    red_dir = tmp_path / "tools" / "ed-reducer-compiler" / "rules" / "reducers"
    red_dir.mkdir(parents=True)
    default_yaml = (
        "slice_name: DemoState\n"
        "module_name: demo\n"
        "reducer_name: reduce_demo\n"
        'description: "Demo slice"\n'
        "fields:\n"
        "  - name: star_system\n"
        '    type: "str | None"\n'
        "    default: null\n"
        "handlers:\n"
        "  - event: FSDJump\n"
        "    role: transition\n"
        "    field_map:\n"
        "      StarSystem: star_system\n"
        "resets:\n"
        "  - event: Undocked\n"
        "    clear_fields: [star_system]\n"
    )
    (red_dir / yaml_filename).write_text(
        yaml_content if yaml_content is not None else default_yaml, encoding="utf-8"
    )
    return tmp_path


def test_gate_validates_yaml_and_fingerprints(tmp_path: Path) -> None:
    repo = _setup_compiler_repo(tmp_path)
    inputs = validate_inputs(repo_root=repo)
    assert inputs.ed_models_version == "0.2.1"
    assert len(inputs.specs) == 1
    assert len(inputs.input_fingerprints) == 3


def test_gate_rejects_mismatched_module_name_and_non_yaml(tmp_path: Path) -> None:
    repo_mismatch = _setup_compiler_repo(tmp_path / "mismatch", yaml_filename="wrong_name.yaml")
    with pytest.raises(ReducerCompileError, match="INV-RED-05"):
        validate_inputs(repo_root=repo_mismatch)

    repo_txt = _setup_compiler_repo(tmp_path / "txt")
    (repo_txt / "tools" / "ed-reducer-compiler" / "rules" / "reducers" / "stray.txt").write_text(
        "oops", encoding="utf-8"
    )
    with pytest.raises(ReducerCompileError, match="INV-RED-05"):
        validate_inputs(repo_root=repo_txt)
