"""Unit tests for Stage 4 synthesizer.py and Stage 0 cli.py (determinism, _generated, drift)."""

from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path

from ed_mutex_resolver.cli import main
from test_gate import _setup_mutex_repo


def test_cli_build_check_status_and_generated_module(tmp_path: Path) -> None:
    repo = _setup_mutex_repo(tmp_path)

    assert main(["build"], repo_root=repo) == 0

    json_path = repo / "data" / "derived" / "ed_mutex_resolver" / "mutex_matrix.json"
    md_path = repo / "docs" / "reference" / "derived" / "ed_mutex_resolver_review.md"
    gen_path = repo / "src" / "ed_state_client" / "_generated" / "mutex_groups.py"

    assert json_path.is_file()
    assert md_path.is_file()
    assert gen_path.is_file()

    # Canonical JSON & propagated corpus_cache evidence
    raw_json = json_path.read_text(encoding="utf-8")
    parsed = json.loads(raw_json)
    assert raw_json == json.dumps(parsed, indent=2, sort_keys=True) + "\n"
    assert parsed["source_evidence"]["corpus_cache"]["snapshot_id"] == "corpus_cache_mutex_test"

    # Mandatory generated banner on Markdown
    assert "DO NOT EDIT BY HAND" in md_path.read_text(encoding="utf-8")[:400]

    # Generated Python module parses cleanly and imports zero tools/*
    gen_source = gen_path.read_text(encoding="utf-8")
    tree = ast.parse(gen_source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("ed_")

    # Check & status pass
    assert main(["check"], repo_root=repo) == 0
    assert main(["status"], repo_root=repo) == 0

    # Drift detection catches edits to _generated/mutex_groups.py
    gen_path.write_text(gen_source + "\n# hand edit\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1


def test_cli_build_blocks_main_branch_without_override(tmp_path: Path) -> None:
    repo = _setup_mutex_repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    assert main(["build"], repo_root=repo) == 1
    assert main(["build", "--allow-main"], repo_root=repo) == 0
