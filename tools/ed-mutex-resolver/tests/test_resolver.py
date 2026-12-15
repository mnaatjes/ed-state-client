"""Unit tests for Stage 2 flag_loader.py and Stage 3 mutex_resolver.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_mutex_resolver.extractors.flag_loader import load_flags
from ed_mutex_resolver.gate import validate_inputs
from ed_mutex_resolver.models import MutexError
from ed_mutex_resolver.resolvers.mutex_resolver import resolve_mutex_matrix
from test_gate import _setup_mutex_repo


def test_resolver_computes_clearing_masks_candidates_and_unmapped_bits(tmp_path: Path) -> None:
    repo = _setup_mutex_repo(tmp_path)
    resolved = resolve_mutex_matrix(load_flags(validate_inputs(repo_root=repo)))

    assert resolved.summary["declared_groups"] == 2
    assert resolved.summary["empirical_contradictions"] == 0

    # flight_regime: DOCKED=1, LANDED=2, SUPERCRUISE=16 -> mask=19
    assert resolved.status_flags_clear_masks["DOCKED"] == (2 | 16)
    assert resolved.status_flags_clear_masks["LANDED"] == (1 | 16)
    assert resolved.status_flags_clear_masks["SUPERCRUISE"] == (1 | 2)

    # thermal: COLD=256, HEAT=512
    assert resolved.status_flags2_clear_masks["COLD"] == 512
    assert resolved.status_flags2_clear_masks["HEAT"] == 256

    # Unmapped observed bit 21 in StatusFlags2 must be flagged
    assert len(resolved.unmapped_observed_bits) == 1
    assert resolved.unmapped_observed_bits[0].bitmask == "StatusFlags2"
    assert resolved.unmapped_observed_bits[0].bit_index == 21
    assert resolved.unmapped_observed_bits[0].observed_count == 12

    # Candidate pairs include (DOCKED, FSD_CHARGING) etc., NOT (FSD_CHARGING, FSD_JUMP) (count=5)
    cand_pairs = {(c.flag_a, c.flag_b) for c in resolved.candidate_pairs}
    assert ("DOCKED", "FSD_CHARGING") in cand_pairs
    assert ("FSD_CHARGING", "FSD_JUMP") not in cand_pairs


def test_resolver_fails_fast_on_empirical_contradiction_and_unknown_flag(tmp_path: Path) -> None:
    # Contradiction: declaring FSD_CHARGING + FSD_JUMP mutex when pair_counts["17:30"] == 5
    repo_contra = _setup_mutex_repo(
        tmp_path / "contra",
        specs_toml=(
            "[groups.bad_fsd]\n"
            'bitmask = "StatusFlags"\n'
            'description = "Invalid mutex"\n'
            'flags = ["FSD_CHARGING", "FSD_JUMP"]\n'
        ),
    )
    with pytest.raises(MutexError, match="Empirical contradiction"):
        resolve_mutex_matrix(load_flags(validate_inputs(repo_root=repo_contra)))

    # Unknown flag name fails fast
    repo_unknown = _setup_mutex_repo(
        tmp_path / "unknown",
        specs_toml=(
            '[groups.bad_name]\nbitmask = "StatusFlags"\nflags = ["DOCKED", "NON_EXISTENT_FLAG"]\n'
        ),
    )
    with pytest.raises(MutexError, match="unknown StatusFlags flag"):
        resolve_mutex_matrix(load_flags(validate_inputs(repo_root=repo_unknown)))
