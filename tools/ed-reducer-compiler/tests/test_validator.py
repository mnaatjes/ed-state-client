"""Unit tests for Stage 2 registry_loader.py and Stage 3 spec_validator.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_reducer_compiler.extractors.registry_loader import load_registry
from ed_reducer_compiler.gate import validate_inputs
from ed_reducer_compiler.models import ReducerCompileError
from ed_reducer_compiler.resolvers.spec_validator import resolve_reducers
from test_gate import _setup_compiler_repo


def test_validator_rejects_unknown_event_and_source_field_inv_red_01(tmp_path: Path) -> None:
    repo_bad_ev = _setup_compiler_repo(
        tmp_path / "bad_ev",
        yaml_content=(
            "slice_name: DemoState\n"
            "module_name: demo\n"
            "reducer_name: reduce_demo\n"
            'description: "Bad event"\n'
            "fields:\n"
            '  - {name: star_system, type: "str | None", default: null}\n'
            "handlers:\n"
            "  - event: FakeEvent\n"
            "    role: transition\n"
            "    field_map: {StarSystem: star_system}\n"
        ),
    )
    with pytest.raises(ReducerCompileError, match="INV-RED-01"):
        resolve_reducers(load_registry(validate_inputs(repo_root=repo_bad_ev)))

    repo_bad_src = _setup_compiler_repo(
        tmp_path / "bad_src",
        yaml_content=(
            "slice_name: DemoState\n"
            "module_name: demo\n"
            "reducer_name: reduce_demo\n"
            'description: "Bad source field"\n'
            "fields:\n"
            '  - {name: star_system, type: "str | None", default: null}\n'
            "handlers:\n"
            "  - event: FSDJump\n"
            "    role: transition\n"
            "    field_map: {NonExistentField: star_system}\n"
        ),
    )
    with pytest.raises(ReducerCompileError, match="INV-RED-01"):
        resolve_reducers(load_registry(validate_inputs(repo_root=repo_bad_src)))


def test_validator_rejects_undeclared_target_field_inv_red_05(tmp_path: Path) -> None:
    repo_bad_dst = _setup_compiler_repo(
        tmp_path / "bad_dst",
        yaml_content=(
            "slice_name: DemoState\n"
            "module_name: demo\n"
            "reducer_name: reduce_demo\n"
            'description: "Bad target"\n'
            "fields:\n"
            '  - {name: star_system, type: "str | None", default: null}\n'
            "handlers:\n"
            "  - event: FSDJump\n"
            "    role: transition\n"
            "    field_map: {StarSystem: undeclared_dst}\n"
        ),
    )
    with pytest.raises(ReducerCompileError, match="INV-RED-05"):
        resolve_reducers(load_registry(validate_inputs(repo_root=repo_bad_dst)))
