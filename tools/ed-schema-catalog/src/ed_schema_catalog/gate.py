"""Stage 1: Version lock gate verifying root pyproject.toml pin == installed ed-models."""

from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

from ed_schema_catalog.models import CatalogError, ValidatedInputManifest


def read_pinned_ed_models_version(pyproject_path: Path) -> str:
    """Read and normalize pinned ed-models version from root pyproject.toml."""
    if not pyproject_path.exists():
        raise CatalogError(f"Root pyproject.toml not found: {pyproject_path}")

    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    ed_models_src = sources.get("ed-models")
    if not isinstance(ed_models_src, dict):
        raise CatalogError(
            "Root pyproject.toml missing [tool.uv.sources.ed-models] version pin (INV-DET-04)."
        )

    rev = ed_models_src.get("rev") or ed_models_src.get("tag")
    if not isinstance(rev, str) or not rev.strip():
        raise CatalogError(
            "Root pyproject.toml [tool.uv.sources.ed-models] must pin an exact 'rev' or 'tag'."
        )
    return rev.strip().lstrip("v")


def validate_inputs(
    *,
    repo_root: Path,
    installed_version: str | None = None,
) -> ValidatedInputManifest:
    """Verify pinned ed-models version matches installed package metadata."""
    pinned = read_pinned_ed_models_version(repo_root / "pyproject.toml")
    if installed_version is None:
        try:
            actual = importlib.metadata.version("ed-models")
        except importlib.metadata.PackageNotFoundError as exc:
            raise CatalogError("ed-models is not installed in the active environment.") from exc
    else:
        actual = installed_version.strip().lstrip("v")

    if pinned != actual:
        raise CatalogError(
            f"INV-DET-04 version mismatch: pyproject.toml pins ed-models=={pinned}, "
            f"but installed version is {actual}. Run `uv sync --all-extras --all-packages`."
        )

    return ValidatedInputManifest(ed_models_version=actual)
