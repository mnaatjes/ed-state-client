"""Unit tests for Stage 4 synthesizer.py and Stage 0 cli.py (dual-mode check, drift, INV-UNI-06)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from ed_corpus_miner.cli import main
from test_reader_and_resolver import _build_fixture_repo


def test_cli_build_local_check_and_offline_ci_check(tmp_path: Path) -> None:
    repo = _build_fixture_repo(tmp_path)

    # 1. Build emits deterministic JSON & Markdown
    rc_build = main(["build"], repo_root=repo)
    assert rc_build == 0

    json_path = repo / "data" / "derived" / "ed_corpus_miner" / "empirical_profile.json"
    md_path = repo / "docs" / "reference" / "derived" / "ed_corpus_miner_summary.md"
    assert json_path.is_file()
    assert md_path.is_file()

    # Verify anonymization and canonical formatting
    raw_json = json_path.read_text(encoding="utf-8")
    assert "SecretPrivateSystem" not in raw_json
    parsed = json.loads(raw_json)
    assert raw_json == json.dumps(parsed, indent=2, sort_keys=True) + "\n"
    assert "DO NOT EDIT BY HAND" in md_path.read_text(encoding="utf-8")[:400]

    # 2. Local full-verification check passes while .local/data/ exists
    assert main(["check"], repo_root=repo) == 0

    # 3. Offline CI check passes after removing .local/data/ completely
    shutil.rmtree(repo / ".local")
    assert main(["check"], repo_root=repo) == 0
    assert main(["status"], repo_root=repo) == 0

    # 4. Offline CI check detects Markdown drift
    md_path.write_text(md_path.read_text(encoding="utf-8") + "\n# manual edit\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1


def test_cli_build_blocks_main_branch_without_override(tmp_path: Path) -> None:
    repo = _build_fixture_repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    assert main(["build"], repo_root=repo) == 1
    assert main(["build", "--allow-main"], repo_root=repo) == 0
