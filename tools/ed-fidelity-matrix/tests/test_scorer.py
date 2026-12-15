"""Unit tests for Stage 2 foundation_loader.py and Stage 3 fidelity_scorer.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_fidelity_matrix.extractors.foundation_loader import load_foundation
from ed_fidelity_matrix.gate import validate_inputs
from ed_fidelity_matrix.models import FidelityError
from ed_fidelity_matrix.resolvers.fidelity_scorer import resolve_fidelity_matrix
from test_gate import _setup_layer1_repo


def test_scorer_ranks_writers_and_maps_snapshot_and_status(tmp_path: Path) -> None:
    repo = _setup_layer1_repo(tmp_path)
    foundation = load_foundation(validate_inputs(repo_root=repo))
    matrix = resolve_fidelity_matrix(foundation)

    # Ignored property 'event' excluded
    assert "event" not in matrix.rankings
    assert matrix.ignored_properties == ("event",)

    # StarSystem: FSDJump (required + empirically observed) beats Location (nullable + unobserved)
    star = matrix.rankings["StarSystem"]
    assert star.primary.model_name == "FSDJump"
    assert star.primary.empirical_observed is True
    assert star.fallbacks[0].model_name == "Location"
    assert star.fallbacks[0].empirical_observed is False
    assert star.state_path == "location.star_system"

    # Flags: StatusTelemetry resolves against empirical event_stats["Status"] -> score 1.0
    flags = matrix.rankings["Flags"]
    assert flags.primary.model_name == "StatusTelemetry"
    assert flags.primary.empirical_observed is True
    assert flags.primary.composite_score == 1.0
    assert flags.state_path == "*unmapped*"

    # Route: snapshot_model resolves against empirical snapshot_stats["NavRoute"]
    route = matrix.rankings["Route"]
    assert route.primary.model_name == "NavRoute"
    assert route.primary.empirical_observed is True
    assert route.primary.field_presence_rate == 1.0


def test_scorer_applies_valid_override_and_rejects_invalid_override(tmp_path: Path) -> None:
    # Valid override pins Location over FSDJump for StarSystem
    repo_ok = _setup_layer1_repo(
        tmp_path / "ok",
        overrides_toml=(
            '[ignored_properties]\nnames = ["event"]\n\n'
            '[primary_overrides]\nStarSystem = "Location"\n\n'
            "[mapped_state_paths]\n"
        ),
    )
    matrix = resolve_fidelity_matrix(load_foundation(validate_inputs(repo_root=repo_ok)))
    assert matrix.rankings["StarSystem"].primary.model_name == "Location"
    assert matrix.rankings["StarSystem"].override_applied is True
    assert matrix.summary["overrides_applied"] == 1

    # Invalid override targeting non-candidate model fails fast
    repo_bad = _setup_layer1_repo(
        tmp_path / "bad",
        overrides_toml=(
            '[ignored_properties]\nnames = ["event"]\n\n'
            '[primary_overrides]\nStarSystem = "NonExistentModel"\n\n'
            "[mapped_state_paths]\n"
        ),
    )
    with pytest.raises(FidelityError, match="not a schema candidate writer"):
        resolve_fidelity_matrix(load_foundation(validate_inputs(repo_root=repo_bad)))
