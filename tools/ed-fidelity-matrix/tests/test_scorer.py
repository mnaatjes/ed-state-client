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


def test_property_aliases_merge_and_effective_cadence(tmp_path: Path) -> None:
    import json

    repo = _setup_layer1_repo(
        tmp_path,
        overrides_toml=(
            '[ignored_properties]\nnames = ["event"]\n\n'
            '[property_aliases]\nhealth = "Health"\n\n'
            "[primary_overrides]\n\n"
            "[mapped_state_paths]\n"
        ),
    )

    # Inject Health (HullDamage, 100% presence) and health (StatusTelemetry, 0% presence at 60/hr)
    sc_path = repo / "data" / "derived" / "ed_schema_catalog" / "schema_catalog.json"
    sc = json.loads(sc_path.read_text(encoding="utf-8"))
    sc["payload"]["property_writers"]["Health"] = [
        {
            "model_name": "HullDamage",
            "category": "journal_event",
            "type_str": "float",
            "is_nullable": False,
            "has_default": False,
        }
    ]
    sc["payload"]["property_writers"]["health"] = [
        {
            "model_name": "StatusTelemetry",
            "category": "status_telemetry",
            "type_str": "float | None",
            "is_nullable": True,
            "has_default": True,
        }
    ]
    sc_path.write_text(json.dumps(sc, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    ep_path = repo / "data" / "derived" / "ed_corpus_miner" / "empirical_profile.json"
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    ep["payload"]["event_stats"]["HullDamage"] = {
        "count": 2,
        "cadence_per_hour": 0.5,
        "median_interval_sec": 1200.0,
        "field_presence_rates": {"Health": 1.0},
    }
    ep_path.write_text(json.dumps(ep, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    matrix = resolve_fidelity_matrix(load_foundation(validate_inputs(repo_root=repo)))
    assert "health" not in matrix.rankings
    health = matrix.rankings["Health"]
    assert health.candidate_count == 2
    assert health.primary.model_name == "HullDamage"
    assert health.fallbacks[0].model_name == "StatusTelemetry"
    assert health.fallbacks[0].score_cadence == 0.0
