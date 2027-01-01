"""Formal CLI entrypoint for ed-coverage-auditor (INV-UNI-04)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ed_coverage_auditor.gate import (
    JSON_OUT_REL,
    load_suite_from_committed_json,
    load_suite_from_staged_snapshot,
)
from ed_coverage_auditor.synthesizer import (
    MD_OUT_REL,
    render_opportunities_json,
    render_opportunities_markdown,
)


def _find_repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _current_git_branch(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 else "unknown"


def _cmd_build(repo_root: Path, allow_main: bool, as_json: bool = False) -> int:
    if _current_git_branch(repo_root) == "main" and not allow_main:
        if as_json:
            print(json.dumps({"status": "error", "error": "build refused on main"}))
        else:
            print("ERROR: INV-UNI-06 refuses `build` on `main` without --allow-main.")
        return 1
    suite = load_suite_from_staged_snapshot(repo_root)
    json_path = repo_root / JSON_OUT_REL
    md_path = repo_root / MD_OUT_REL
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(render_opportunities_json(suite), encoding="utf-8")
    md_path.write_text(render_opportunities_markdown(suite), encoding="utf-8")
    if as_json:
        print(json.dumps({"status": "ok", "opportunities": len(suite.opportunities)}))
    else:
        print(
            f"[BUILD PASS] ed-coverage-auditor wrote {JSON_OUT_REL} and {MD_OUT_REL} "
            f"(opportunities={len(suite.opportunities)})."
        )
    return 0


def _cmd_check(repo_root: Path, as_json: bool = False) -> int:
    suite = load_suite_from_committed_json(repo_root)
    expected_json = render_opportunities_json(suite)
    expected_md = render_opportunities_markdown(suite)

    actual_json = (repo_root / JSON_OUT_REL).read_text(encoding="utf-8")
    actual_md = (repo_root / MD_OUT_REL).read_text(encoding="utf-8")

    if actual_json != expected_json or actual_md != expected_md:
        if as_json:
            print(json.dumps({"status": "drift", "snapshot_id": suite.snapshot_id}))
        else:
            print("[CHECK FAIL] ed-coverage-auditor derived artifacts are out of sync.")
        return 1
    if as_json:
        print(
            json.dumps(
                {
                    "status": "ok",
                    "snapshot_id": suite.snapshot_id,
                    "opportunities": len(suite.opportunities),
                }
            )
        )
    else:
        print(
            f"[CHECK PASS] ed-coverage-auditor in sync "
            f"(snapshot={suite.snapshot_id}, opportunities={len(suite.opportunities)})."
        )
    return 0


def _cmd_status(repo_root: Path, as_json: bool = False) -> int:
    suite = load_suite_from_committed_json(repo_root)
    if as_json:
        print(
            json.dumps(
                {
                    "tool": "ed-coverage-audit",
                    "snapshot_id": suite.snapshot_id,
                    "total_variances": suite.total_variances,
                    "opportunities": len(suite.opportunities),
                }
            )
        )
    else:
        print(
            f"ed-coverage-auditor: snapshot={suite.snapshot_id}, "
            f"total_variances={suite.total_variances}, opportunities={len(suite.opportunities)}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for `ed-coverage-audit`."""
    parser = argparse.ArgumentParser(prog="ed-coverage-audit")
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="Generate coverage_opportunities.json and .md")
    b.add_argument("--allow-main", action="store_true", help="Allow build on main branch")
    b.add_argument("--json", action="store_true", dest="as_json")
    c = sub.add_parser("check", help="Read-only drift check")
    c.add_argument("--json", action="store_true", dest="as_json")
    s = sub.add_parser("status", help="Show committed audit status")
    s.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    root = _find_repo_root()
    if args.command == "build":
        return _cmd_build(root, args.allow_main, as_json=args.as_json)
    if args.command == "check":
        return _cmd_check(root, as_json=args.as_json)
    return _cmd_status(root, as_json=args.as_json)


if __name__ == "__main__":
    sys.exit(main())
