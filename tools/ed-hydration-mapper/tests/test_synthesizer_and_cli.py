"""Unit tests for Stage 4 synthesizer.py and Stage 0 cli.py (determinism, drift, INV-UNI-06)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ed_hydration_mapper.cli import main
from test_gate import _setup_hydration_repo


def test_cli_build_check_status_and_drift_detection(tmp_path: Path) -> None:
    repo = _setup_hydration_repo(tmp_path)

    assert main(["build"], repo_root=repo) == 0

    json_path = repo / "data" / "derived" / "ed_hydration_mapper" / "snapshot_hydration_map.json"
    md_path = repo / "docs" / "reference" / "derived" / "snapshot_hydration_map.md"
    assert json_path.is_file()
    assert md_path.is_file()

    raw_json = json_path.read_text(encoding="utf-8")
    parsed = json.loads(raw_json)
    assert raw_json == json.dumps(parsed, indent=2, sort_keys=True) + "\n"
    assert parsed["source_evidence"]["corpus_cache"]["snapshot_id"] == (
        "corpus_cache_hydration_test"
    )
    assert "DO NOT EDIT BY HAND" in md_path.read_text(encoding="utf-8")[:400]

    assert main(["check"], repo_root=repo) == 0
    assert main(["status"], repo_root=repo) == 0

    md_path.write_text(md_path.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1


def test_cli_build_blocks_main_branch_without_override(tmp_path: Path) -> None:
    repo = _setup_hydration_repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    assert main(["build"], repo_root=repo) == 1
    assert main(["build", "--allow-main"], repo_root=repo) == 0
