"""Unit tests for Stage 2 hydration_loader.py and Stage 3 hydration_resolver.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_hydration_mapper.extractors.hydration_loader import load_hydration_inputs
from ed_hydration_mapper.gate import validate_inputs
from ed_hydration_mapper.models import HydrationError
from ed_hydration_mapper.resolvers.hydration_resolver import resolve_hydration_map
from test_gate import _setup_hydration_repo


def test_resolver_orders_cold_start_overlays_empirical_and_detects_drift(tmp_path: Path) -> None:
    repo = _setup_hydration_repo(tmp_path)
    resolved = resolve_hydration_map(load_hydration_inputs(validate_inputs(repo_root=repo)))

    assert resolved.cold_start_order == ("Status", "Cargo")
    assert resolved.snapshots["Status"].observed_snapshot_count == 500
    assert resolved.snapshots["Cargo"].observed_snapshot_count == 5
    assert resolved.snapshots["Cargo"].observed_trigger_counts == {"Cargo": 3}

    # Market is a snapshot_model in schema_catalog but omitted from rules -> unmapped drift
    assert resolved.unmapped_schema_snapshots == ("Market",)

    # Music -> Cargo observed empirically but not curated in trigger_events -> HITL signal
    assert len(resolved.uncurated_empirical_triggers) == 1
    assert resolved.uncurated_empirical_triggers[0].journal_event == "Music"
    assert resolved.uncurated_empirical_triggers[0].snapshot_event == "Cargo"
    assert resolved.uncurated_empirical_triggers[0].observed_count == 2


def test_resolver_fails_fast_on_unknown_slice_or_event(tmp_path: Path) -> None:
    repo_bad_slice = _setup_hydration_repo(
        tmp_path / "bad_slice",
        rules_toml=(
            '[state_slices]\nnames = ["status"]\n\n'
            "[snapshots.Status]\n"
            'companion_file = "Status.json"\n'
            'target_slice = "undeclared_slice"\n'
            "hydration_priority = 10\n"
            'trigger_events = ["LoadGame"]\n\n'
            "[lifecycle_resets.Undocked]\n"
            'clears_slices = ["status"]\n'
        ),
    )
    with pytest.raises(HydrationError, match="undeclared target_slice"):
        resolve_hydration_map(load_hydration_inputs(validate_inputs(repo_root=repo_bad_slice)))

    repo_bad_event = _setup_hydration_repo(
        tmp_path / "bad_event",
        rules_toml=(
            '[state_slices]\nnames = ["status"]\n\n'
            "[snapshots.Status]\n"
            'companion_file = "Status.json"\n'
            'target_slice = "status"\n'
            "hydration_priority = 10\n"
            'trigger_events = ["LoadGame"]\n\n'
            "[lifecycle_resets.NonExistentEvent]\n"
            'clears_slices = ["status"]\n'
        ),
    )
    with pytest.raises(HydrationError, match="does not exist"):
        resolve_hydration_map(load_hydration_inputs(validate_inputs(repo_root=repo_bad_event)))
