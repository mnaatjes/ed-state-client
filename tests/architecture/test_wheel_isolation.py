"""Automated wheel packaging isolation gate (ADR 0001 INV-BND-03)."""

from __future__ import annotations

import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = REPO_ROOT / "pyproject.toml"

FORBIDDEN_WHEEL_PREFIXES: tuple[str, ...] = (
    "tools/",
    "data/",
    ".local/",
    "architecture/",
    "docs/",
    "ed_data_sync/",
    "ed_schema_catalog/",
    "ed_corpus_miner/",
    "ed_fidelity_matrix/",
    "ed_mutex_resolver/",
    "ed_hydration_mapper/",
    "ed_reducer_compiler/",
    "ed_coverage_auditor/",
)

FORBIDDEN_ROOT_SCRIPTS: frozenset[str] = frozenset(
    {
        "ed-data-sync",
        "ed-schema-catalog",
        "ed-corpus-mine",
        "ed-fidelity-matrix",
        "ed-mutex-resolve",
        "ed-hydration-map",
        "ed-state-derive",
        "ed-coverage-audit",
    }
)


def test_inv_bnd_03_pyproject_wheel_target_is_strictly_runtime_package() -> None:
    """INV-BND-03: Root pyproject.toml must package only src/ed_state_client and no dev CLIs."""
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    packages = (
        data.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("wheel", {})
        .get("packages", [])
    )
    assert packages == ["src/ed_state_client"], (
        f"Expected wheel packages=['src/ed_state_client'], got {packages!r}"
    )

    root_scripts = set(data.get("project", {}).get("scripts", {}).keys())
    leaked = root_scripts & FORBIDDEN_ROOT_SCRIPTS
    assert not leaked, f"Dev-only CLI(s) leaked into root [project.scripts]: {sorted(leaked)}"


def test_inv_bnd_03_built_wheel_contains_zero_dev_tools_or_data(tmp_path: Path) -> None:
    """INV-BND-03: Building a wheel must emit only ed_state_client/* and dist-info metadata."""
    uv_bin = shutil.which("uv")
    assert uv_bin is not None, "uv must be available to verify wheel packaging isolation"

    res = subprocess.run(
        [uv_bin, "build", "--wheel", "--out-dir", str(tmp_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"uv build --wheel failed:\n{res.stderr}"

    wheels = list(tmp_path.glob("*.whl"))
    assert len(wheels) == 1, f"Expected 1 built wheel, found {wheels}"

    with zipfile.ZipFile(wheels[0]) as zf:
        members = zf.namelist()

    leaked_members = [m for m in members if m.startswith(FORBIDDEN_WHEEL_PREFIXES)]
    assert not leaked_members, f"Forbidden files leaked into wheel: {leaked_members}"
    assert any(m.startswith("ed_state_client/") for m in members), (
        "Runtime package missing from wheel"
    )
