"""Unit tests for Stage 4 synthesizer.py & Stage 0 cli.py (INV-RED-02, INV-RED-04, INV-RED-06)."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from ed_reducer_compiler.cli import main
from test_gate import _setup_compiler_repo


def test_cli_build_check_drift_and_orphan_detection(tmp_path: Path) -> None:
    repo = _setup_compiler_repo(tmp_path)

    assert main(["build"], repo_root=repo) == 0

    gen_py = repo / "src" / "ed_state_client" / "_generated" / "reducers" / "demo.py"
    assert gen_py.is_file()
    source = gen_py.read_text(encoding="utf-8")
    assert "DO NOT EDIT BY HAND" in source[:200]
    ast.parse(source)

    # Check & status pass
    assert main(["check"], repo_root=repo) == 0
    assert main(["status"], repo_root=repo) == 0

    # INV-RED-06: Orphan generated file causes check to fail
    orphan = gen_py.with_name("orphan_slice.py")
    orphan.write_text("# orphan\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1
    orphan.unlink()

    # INV-RED-02: Hand-edit drift causes check to fail
    gen_py.write_text(source + "\n# manual edit\n", encoding="utf-8")
    assert main(["check"], repo_root=repo) == 1


def test_cli_build_blocks_main_branch_inv_red_04(tmp_path: Path) -> None:
    repo = _setup_compiler_repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    assert main(["build"], repo_root=repo) == 1
    assert main(["build", "--allow-main"], repo_root=repo) == 0
