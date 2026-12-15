"""Automated architectural enforcement for RFC 0003 staging & ed-data-sync invariants (ADR 0001)."""

from __future__ import annotations

import ast
import subprocess
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = REPO_ROOT / "tools"
SOURCES_TOML = TOOLS_DIR / "ed-data-sync" / "sources.toml"

VALID_ADAPTERS: frozenset[str] = frozenset({"sqlite_backup", "file_copy", "http_download"})
VALID_FORMATS: frozenset[str] = frozenset({"sqlite", "json", "jsonl", "json.gz", "jsonl.gz", "csv"})
FORBIDDEN_TRACKED_SUFFIXES: tuple[str, ...] = (
    ".db",
    ".sqlite",
    ".sqlite3",
    ".json.gz",
    ".jsonl.gz",
)


def test_inv_stg_01_local_dir_is_gitignored_and_untracked() -> None:
    """INV-STG-01: .local/data must be gitignored with zero tracked .local/ or binary files."""
    res_ignore = subprocess.run(
        ["git", "check-ignore", "-q", ".local/data"],
        cwd=REPO_ROOT,
        check=False,
    )
    assert res_ignore.returncode == 0, ".local/data is NOT gitignored (INV-STG-01)"

    res_local = subprocess.run(
        ["git", "ls-files", ".local/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert res_local.stdout.strip() == "", f"Tracked files found under .local/: {res_local.stdout}"

    res_all = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    bad_files = [
        line for line in res_all.stdout.splitlines() if line.endswith(FORBIDDEN_TRACKED_SUFFIXES)
    ]
    assert not bad_files, f"Forbidden binary snapshot files tracked in Git: {bad_files}"


def test_inv_bnd_04_and_inv_stg_04_sources_toml_contract() -> None:
    """INV-BND-04 & INV-STG-04: sources.toml uses valid adapters/formats; never pins ed-models."""
    if not SOURCES_TOML.exists():
        return

    data = tomllib.loads(SOURCES_TOML.read_text(encoding="utf-8"))
    sources = data.get("sources", {})
    assert isinstance(sources, dict)

    violations: list[str] = []
    for name, cfg in sources.items():
        if name in {"ed-models", "ed_models"}:
            violations.append(
                "INV-BND-04: ed-models must stay in root pyproject.toml, not sources.toml"
            )
        adapter = cfg.get("adapter")
        fmt = cfg.get("format")
        if adapter not in VALID_ADAPTERS:
            violations.append(f"Source '{name}' declares invalid adapter '{adapter}'")
        if fmt not in VALID_FORMATS:
            violations.append(f"Source '{name}' declares invalid format '{fmt}'")

    assert not violations, "sources.toml contract violations:\n" + "\n".join(violations)


def test_inv_top_02_only_ed_data_sync_writes_staging_manifest_or_snapshots() -> None:
    """INV-TOP-02: No tool other than ed-data-sync may write to manifest.json or snapshots/."""
    if not TOOLS_DIR.exists():
        return

    violations: list[str] = []
    for tool_dir in sorted(TOOLS_DIR.iterdir()):
        if (
            not tool_dir.is_dir()
            or tool_dir.name == "ed-data-sync"
            or tool_dir.name.startswith(".")
        ):
            continue
        src_dir = tool_dir / "src"
        if not src_dir.exists():
            continue
        for py_file in sorted(src_dir.rglob("*.py")):
            text = py_file.read_text(encoding="utf-8")
            tree = ast.parse(text, filename=str(py_file))
            rel = py_file.relative_to(REPO_ROOT)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in {"write_text", "write_bytes"}:
                        snippet = ast.get_source_segment(text, node) or ""
                        if "manifest.json" in snippet or "snapshots" in snippet:
                            violations.append(f"{rel}:{node.lineno} writes to staging store")

    assert not violations, "INV-TOP-02 violated:\n" + "\n".join(violations)
