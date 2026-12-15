"""Unit tests for Stage 4 synthesizer.py and Stage 0 cli.py (determinism, drift, INV-UNI-06)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ed_fidelity_matrix.cli import main
from test_gate import _setup_layer1_repo


def test_cli_build_check_status_and_drift_detection(tmp_path: Path) -> None:
    repo = _setup_layer1_repo(tmp_path)

    assert main(["build"], repo_root=repo) == 0

    json_path = repo / "data" / "derived" / "ed_fidelity_matrix" / "property_event_matrix.json"
    map_path = repo / "docs" / "reference" / "derived" / "canonical_property_map.md"
    review_path = repo / "docs" / "reference" / "derived" / "ed_fidelity_matrix_review.md"

    assert json_path.is_file()
    assert map_path.is_file()
    assert review_path.is_file()

    # Canonical JSON & propagated corpus_cache evidence
    raw = json_path.read_text(encoding="utf-8")
    parsed = json.loads(raw)
    assert raw == json.dumps(parsed, indent=2, sort_keys=True) + "\n"
    assert parsed["source_evidence"]["corpus_cache"]["snapshot_id"] == "corpus_cache_test"

    # Mandatory generated banners
    assert "DO NOT EDIT BY HAND" in map_path.read_text(encoding="utf-8")[:400]
    assert "DO NOT EDIT BY HAND" in review_path.read_text(encoding="utf-8")[:400]

    # Check & status pass
    assert main(["check"], repo_root=repo) == 0
    assert main(["status"], repo_root=repo) == 0

    # Drift detection catches manual edits
    map_path.write_text(map_path.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1


def test_cli_build_blocks_main_branch_without_override(tmp_path: Path) -> None:
    repo = _setup_layer1_repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    assert main(["build"], repo_root=repo) == 1
    assert main(["build", "--allow-main"], repo_root=repo) == 0
