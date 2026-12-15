#!/usr/bin/env python3
"""Downstream Quality & Invariant Verification Runner (ADR 0001)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VENV_BIN = REPO_ROOT / ".venv" / "bin"
TOOLS_DIR = REPO_ROOT / "tools"


def get_bin(cmd_name: str) -> str:
    venv_candidate = VENV_BIN / cmd_name
    if venv_candidate.exists():
        return str(venv_candidate)
    path_bin = shutil.which(cmd_name)
    if path_bin:
        return path_bin
    return cmd_name


def discover_pipeline_check_commands() -> list[tuple[str, list[str]]]:
    """Auto-discover read-only `<cli> check` commands for implemented derivation pipelines."""
    commands: list[tuple[str, list[str]]] = []
    if not TOOLS_DIR.exists():
        return commands

    for tool_dir in sorted(TOOLS_DIR.iterdir()):
        if (
            not tool_dir.is_dir()
            or tool_dir.name == "ed-data-sync"
            or tool_dir.name.startswith(".")
        ):
            continue
        pyproject = tool_dir / "pyproject.toml"
        if not pyproject.exists():
            continue
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        scripts = data.get("project", {}).get("scripts", {})
        for cli_name in sorted(scripts.keys()):
            commands.append(
                (
                    f"Derivation drift check ({cli_name} check)",
                    [get_bin("uv"), "run", cli_name, "check"],
                )
            )
    return commands


def run_checks() -> int:
    checks: list[tuple[str, list[str]]] = [
        ("Pre-commit hooks", [get_bin("pre-commit"), "run", "--all-files"]),
        ("Import linter boundary contracts", [get_bin("lint-imports")]),
        ("Static type verification", [get_bin("mypy"), "--strict", "src/", "tests/architecture/"]),
        ("Unit and architectural compliance tests", [get_bin("pytest"), "tests/"]),
    ]
    checks.extend(discover_pipeline_check_commands())

    for name, cmd in checks:
        print(f"\n[RUNNING] {name}...")
        res = subprocess.run(cmd, cwd=REPO_ROOT)
        if res.returncode != 0:
            print(f"[FAILED] {name}")
            return res.returncode
        print(f"[PASSED] {name}")

    print("\nAll Downstream Quality & Invariant Gates Passed.")
    return 0


if __name__ == "__main__":
    os.chdir(REPO_ROOT)
    sys.exit(run_checks())
