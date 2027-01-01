"""Stage 0: Formal CLI entrypoint for Pipeline 2 (`uv run ed-corpus-mine build|check|status`)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console

from ed_corpus_miner.extractors.corpus_reader import extract_corpus
from ed_corpus_miner.gate import has_local_snapshot, load_miner_config, validate_inputs
from ed_corpus_miner.models import MinerError, ResolvedProfile
from ed_corpus_miner.resolvers.profile_resolver import resolve_profile
from ed_corpus_miner.synthesizer import (
    PIPELINE_NAME,
    check_full_artifacts,
    check_offline_artifacts,
    write_artifacts,
)


def _find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists() and (parent / "tools").is_dir():
            return parent
    return Path.cwd()


def _current_git_branch(repo_root: Path) -> str | None:
    if not (repo_root / ".git").exists():
        return None
    for cmd in (
        ["git", "symbolic-ref", "--short", "HEAD"],
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
    ):
        res = subprocess.run(
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    return None


def _run_pipeline(repo_root: Path, snapshot_id: str | None = None) -> ResolvedProfile:
    manifest = validate_inputs(repo_root=repo_root, snapshot_id=snapshot_id)
    extracted = extract_corpus(manifest)
    return resolve_profile(extracted)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-corpus-mine",
        description="Pipeline 2: Empirical gameplay telemetry profiler over staged snapshots.",
    )
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="Mine staged snapshot into empirical_profile.json.")
    build_p.add_argument(
        "--snapshot",
        dest="snapshot_id",
        default=None,
        help="Specific registered snapshot_id to mine (defaults to active corpus_cache).",
    )
    build_p.add_argument(
        "--allow-main",
        action="store_true",
        help="Override INV-UNI-06 non-main branch guard (not recommended).",
    )
    build_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    chk_p = sub.add_parser(
        "check",
        help="Read-only CI/local drift gate verifying committed artifacts (offline-capable).",
    )
    chk_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    st_p = sub.add_parser(
        "status",
        help="Display committed profile provenance, summary counts, and local snapshot status.",
    )
    st_p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    return parser


def main(argv: Sequence[str] | None = None, *, repo_root: Path | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    console = Console()
    root = (repo_root or _find_repo_root()).resolve()

    try:
        if args.command == "build":
            branch = _current_git_branch(root)
            if branch == "main" and not args.allow_main:
                raise MinerError(
                    "INV-UNI-06 violation: refusing to run `build` on branch 'main'. "
                    "Checkout a feature/chore branch or pass --allow-main."
                )
            resolved = _run_pipeline(root, snapshot_id=args.snapshot_id)
            json_path, md_path = write_artifacts(repo_root=root, resolved=resolved)
            ev = resolved.manifest.evidence
            console.print(
                f"[bold green][BUILT][/bold green] snapshot={ev.snapshot_id} "
                f"mined={resolved.summary['mined_rows']}/{resolved.summary['total_rows_scanned']} "
                f"events={resolved.summary['distinct_events']} "
                f"transitions={resolved.summary['distinct_transitions']}"
            )
            console.print(f"  JSON:     {json_path.relative_to(root).as_posix()}")
            console.print(f"  Markdown: {md_path.relative_to(root).as_posix()}")
            return 0

        if args.command == "check":
            cfg = load_miner_config(root)
            offline_diffs, snapshot_id = check_offline_artifacts(
                repo_root=root,
                expected_config_fingerprint=(cfg.config_rel_path, cfg.config_sha256),
            )
            if offline_diffs:
                for diff in offline_diffs:
                    console.print(f"[bold red][DRIFT][/bold red] {diff}", highlight=False)
                return 1

            if snapshot_id is not None and has_local_snapshot(root, snapshot_id):
                resolved = _run_pipeline(root, snapshot_id=snapshot_id)
                full_diffs = check_full_artifacts(repo_root=root, resolved=resolved)
                if full_diffs:
                    for diff in full_diffs:
                        console.print(f"[bold red][DRIFT][/bold red] {diff}", highlight=False)
                    return 1
                console.print(
                    f"[bold green][CHECK PASS][/bold green] ed-corpus-miner in sync "
                    f"(local full re-mine verified: snapshot={snapshot_id}, "
                    f"mined={resolved.summary['mined_rows']}, "
                    f"events={resolved.summary['distinct_events']})."
                )
                return 0

            console.print(
                f"[bold green][CHECK PASS][/bold green] ed-corpus-miner in sync "
                f"(offline CI mode verified: snapshot={snapshot_id})."
            )
            return 0

        if args.command == "status":
            cfg = load_miner_config(root)
            offline_diffs, snapshot_id = check_offline_artifacts(
                repo_root=root,
                expected_config_fingerprint=(cfg.config_rel_path, cfg.config_sha256),
            )
            local_present = bool(snapshot_id and has_local_snapshot(root, snapshot_id))
            sync_label = (
                "[bold green]IN SYNC[/bold green]"
                if not offline_diffs
                else "[bold yellow]DRIFT[/bold yellow]"
            )
            console.print(
                f"Pipeline: ed-corpus-miner | Snapshot: {snapshot_id or 'none'} | "
                f"Local Snapshot: {'present' if local_present else 'absent (offline)'} | "
                f"Status: {sync_label}"
            )
            json_path = root / "data" / "derived" / PIPELINE_NAME / "empirical_profile.json"
            if json_path.exists():
                data = json.loads(json_path.read_text(encoding="utf-8"))
                summary = data.get("payload", {}).get("summary", {})
                if isinstance(summary, dict):
                    for k, v in sorted(summary.items()):
                        console.print(f"  {k}: {v}")
            return 0

    except MinerError as exc:
        console.print(f"[bold red][ERROR][/bold red] {exc}", highlight=False)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
