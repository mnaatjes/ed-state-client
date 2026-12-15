"""Unit tests for Stage 4 determinism, drift detection, and non-main build guard."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ed_schema_catalog.cli import main
from ed_schema_catalog.extractors.schema_inspector import inspect_ed_models
from ed_schema_catalog.models import ValidatedInputManifest
from ed_schema_catalog.resolvers.catalog_resolver import resolve_catalog
from ed_schema_catalog.synthesizer import (
    check_artifacts,
    render_catalog_json,
    render_catalog_markdown,
    write_artifacts,
)


def test_synthesizer_is_byte_for_byte_deterministic_and_detects_drift(tmp_path: Path) -> None:
    manifest = ValidatedInputManifest(ed_models_version="0.2.1")
    resolved = resolve_catalog(inspect_ed_models(manifest))

    json_a = render_catalog_json(resolved)
    json_b = render_catalog_json(resolved)
    assert json_a == json_b

    md_a = render_catalog_markdown(resolved)
    md_b = render_catalog_markdown(resolved)
    assert md_a == md_b
    assert "DO NOT EDIT BY HAND" in md_a

    parsed = json.loads(json_a)
    assert parsed["pipeline_name"] == "ed_schema_catalog"
    assert parsed["upstream_versions"] == {"ed-models": "0.2.1"}

    json_path, _ = write_artifacts(repo_root=tmp_path, resolved=resolved)
    assert check_artifacts(repo_root=tmp_path, resolved=resolved) == []

    # Simulate hand-edit drift
    json_path.write_text(json_a + "\n", encoding="utf-8")
    diffs = check_artifacts(repo_root=tmp_path, resolved=resolved)
    assert len(diffs) == 1
    assert "Drift detected" in diffs[0]


def test_cli_blocks_build_on_main_branch_unless_allow_main(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "pyproject.toml").write_text(
        """
[tool.uv.sources]
ed-models = { git = "https://github.com/mnaatjes/ed-models.git", rev = "v0.2.1" }
""",
        encoding="utf-8",
    )

    rc_blocked = main(["build"], repo_root=tmp_path)
    assert rc_blocked == 1

    rc_allowed = main(["build", "--allow-main"], repo_root=tmp_path)
    assert rc_allowed == 0
    assert main(["check"], repo_root=tmp_path) == 0
