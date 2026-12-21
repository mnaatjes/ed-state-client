"""Stage 1: Staged diagnostics snapshot reader and offline check loader."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ed_coverage_auditor.models import CoverageAuditSuite, CoverageOpportunity

MANIFEST_REL = ".local/data/manifest.json"
JSON_OUT_REL = "data/derived/ed_coverage_auditor/coverage_opportunities.json"
MD_OUT_REL = "docs/reference/derived/coverage_opportunities.md"


def load_suite_from_staged_snapshot(repo_root: Path) -> CoverageAuditSuite:
    """Read the latest staged diagnostics snapshot from .local/data/manifest.json."""
    manifest_path = repo_root / MANIFEST_REL
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Missing {MANIFEST_REL}; run `uv run ed-data-sync pull --source diagnostics` first."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    active_id = manifest.get("active", {}).get("diagnostics")
    snaps = [s for s in manifest.get("snapshots", []) if s.get("snapshot_id") == active_id]
    if not snaps:
        raise FileNotFoundError(
            "No active 'diagnostics' snapshot in manifest.json; "
            "run `uv run ed-data-sync pull --source diagnostics`."
        )
    latest = snaps[-1]
    db_path = repo_root / ".local" / "data" / str(latest["relative_path"])
    if not db_path.exists():
        raise FileNotFoundError(f"Staged snapshot file missing: {db_path}")

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        total = conn.execute("SELECT COUNT(*) FROM reducer_variances").fetchone()[0]
        rows = conn.execute(
            "SELECT variance_type, event_name, reducer_name, property_name, COUNT(*) "
            "FROM reducer_variances WHERE has_variance = 1 "
            "GROUP BY 1, 2, 3, 4 ORDER BY COUNT(*) DESC, 1, 2, 3, 4"
        ).fetchall()
    finally:
        conn.close()

    opportunities = tuple(
        CoverageOpportunity(
            variance_type=str(r[0]),
            event_name=str(r[1]),
            reducer_name=str(r[2]),
            property_name=str(r[3]),
            count=int(r[4]),
        )
        for r in rows
    )
    return CoverageAuditSuite(
        snapshot_id=str(latest["snapshot_id"]),
        snapshot_sha256=str(latest["sha256"]),
        total_variances=int(total),
        opportunities=opportunities,
    )


def load_suite_from_committed_json(repo_root: Path) -> CoverageAuditSuite:
    """Load committed Tier-2 JSON for offline CI drift verification (INV-DET-01)."""
    json_path = repo_root / JSON_OUT_REL
    if not json_path.exists():
        raise FileNotFoundError(f"Missing committed artifact: {JSON_OUT_REL}")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    snap_id = str(data.get("source_evidence", {}).get("diagnostics_snapshot_id", ""))
    fp = str(data.get("input_fingerprints", {}).get("diagnostics_snapshot", ""))
    sha = fp.removeprefix("sha256:")
    payload = data.get("payload", {})
    total = int(payload.get("total_variances", 0))
    opps = tuple(
        CoverageOpportunity(
            variance_type=str(item["variance_type"]),
            event_name=str(item["event_name"]),
            reducer_name=str(item["reducer_name"]),
            property_name=str(item["property_name"]),
            count=int(item["count"]),
        )
        for item in payload.get("opportunities", [])
    )
    return CoverageAuditSuite(
        snapshot_id=snap_id,
        snapshot_sha256=sha,
        total_variances=total,
        opportunities=opps,
    )
