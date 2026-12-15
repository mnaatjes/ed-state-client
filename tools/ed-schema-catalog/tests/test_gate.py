"""Unit tests for Stage 1 version lock gate (INV-DET-04)."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_schema_catalog.gate import read_pinned_ed_models_version, validate_inputs
from ed_schema_catalog.models import CatalogError


def test_read_pinned_version_strips_leading_v(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        """
[tool.uv.sources]
ed-models = { git = "https://github.com/mnaatjes/ed-models.git", rev = "v0.2.1" }
""",
        encoding="utf-8",
    )
    assert read_pinned_ed_models_version(pyproject) == "0.2.1"


def test_validate_inputs_passes_when_versions_match(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[tool.uv.sources]
ed-models = { git = "https://github.com/mnaatjes/ed-models.git", rev = "v0.2.1" }
""",
        encoding="utf-8",
    )
    manifest = validate_inputs(repo_root=tmp_path, installed_version="0.2.1")
    assert manifest.ed_models_version == "0.2.1"


def test_validate_inputs_fails_fast_on_version_mismatch(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[tool.uv.sources]
ed-models = { git = "https://github.com/mnaatjes/ed-models.git", rev = "v0.2.1" }
""",
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="INV-DET-04"):
        validate_inputs(repo_root=tmp_path, installed_version="0.3.0")
