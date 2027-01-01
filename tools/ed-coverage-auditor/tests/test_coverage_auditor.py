"""Unit tests for ed-coverage-auditor."""

from __future__ import annotations

import json
from pathlib import Path

from ed_coverage_auditor.cli import main
from ed_coverage_auditor.gate import load_suite_from_committed_json
from ed_coverage_auditor.models import CoverageAuditSuite, CoverageOpportunity
from ed_coverage_auditor.synthesizer import render_opportunities_json, render_opportunities_markdown


def test_render_opportunities_json_and_markdown_deterministic() -> None:
    suite = CoverageAuditSuite(
        snapshot_id="diag_001",
        snapshot_sha256="abc123",
        total_variances=2,
        opportunities=(
            CoverageOpportunity(
                variance_type="missing_reducer",
                event_name="FSDJump",
                reducer_name="LocationReducer",
                property_name="StarSystem",
                count=2,
            ),
        ),
    )
    rendered_json = render_opportunities_json(suite)
    parsed = json.loads(rendered_json)
    assert parsed["input_fingerprints"]["diagnostics_snapshot"] == "sha256:abc123"
    assert len(parsed["payload"]["opportunities"]) == 1
    assert "FSDJump" in render_opportunities_markdown(suite)


def test_offline_committed_json_roundtrip_and_cli_status(
    tmp_path: Path, capsys: object, monkeypatch: object
) -> None:
    suite = CoverageAuditSuite(
        snapshot_id="diag_002",
        snapshot_sha256="def456",
        total_variances=0,
        opportunities=(),
    )
    json_path = (
        tmp_path / "data" / "derived" / "ed_coverage_auditor" / "coverage_opportunities.json"
    )
    json_path.parent.mkdir(parents=True)
    json_path.write_text(render_opportunities_json(suite), encoding="utf-8")

    loaded = load_suite_from_committed_json(tmp_path)
    assert loaded.snapshot_id == "diag_002"
    assert loaded.snapshot_sha256 == "def456"

    monkeypatch.setattr("ed_coverage_auditor.cli._find_repo_root", lambda: tmp_path)  # type: ignore[attr-defined]
    assert main(["status", "--json"]) == 0
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert json.loads(out)["snapshot_id"] == "diag_002"
