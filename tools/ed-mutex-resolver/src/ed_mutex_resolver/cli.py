"""Stage 0: CLI entrypoint for Pipeline 4 (`uv run ed-mutex-resolve build|check|status`)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console

from ed_mutex_resolver.extractors.flag_loader import load_flags
from ed_mutex_resolver.gate import validate_inputs
from ed_mutex_resolver.models import MutexError, ResolvedMutexMatrix
from ed_mutex_resolver.resolvers.mutex_resolver import resolve_mutex_matrix
from ed_mutex_resolver.synthesizer import check_artifacts, write_artifacts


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


def _run_pipeline(repo_root: Path) -> ResolvedMutexMatrix:
    inputs = validate_inputs(repo_root=repo_root)
    extracted = load_flags(inputs)
    return resolve_mutex_matrix(extracted)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-mutex-resolve",
        description="Pipeline 4: Mutual-exclusivity and bitmask clearing invariant resolver.",
    )
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser(
        "build",
        help="Generate mutex_matrix.json, review Markdown, and _generated/mutex_groups.py.",
    )
    build_p.add_argument(
        "--allow-main",
        action="store_true",
        help="Override INV-UNI-06 non-main branch guard (not recommended).",
    )
    sub.add_parser("check", help="100% offline CI drift gate verifying committed artifacts match.")
    sub.add_parser("status", help="Display validated group counts, drift bits, and sync status.")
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
                raise MutexError(
                    "INV-UNI-06 violation: refusing to run `build` on branch 'main'. "
                    "Checkout a feature/chore branch or pass --allow-main."
                )
            resolved = _run_pipeline(root)
            json_path, md_path, gen_path = write_artifacts(repo_root=root, resolved=resolved)
            s = resolved.summary
            console.print(
                f"[bold green][BUILT][/bold green] ed-models=={resolved.inputs.ed_models_version} "
                f"groups={s['declared_groups']} "
                f"candidates={s['candidate_mutex_pairs']} "
                f"unmapped_bits={s['unmapped_observed_bits']}"
            )
            console.print(f"  JSON:      {json_path.relative_to(root).as_posix()}")
            console.print(f"  Review:    {md_path.relative_to(root).as_posix()}")
            console.print(f"  Generated: {gen_path.relative_to(root).as_posix()}")
            return 0

        if args.command == "check":
            resolved = _run_pipeline(root)
            diffs = check_artifacts(repo_root=root, resolved=resolved)
            if diffs:
                for diff in diffs:
                    console.print(f"[bold red][DRIFT][/bold red] {diff}", highlight=False)
                return 1
            s = resolved.summary
            console.print(
                f"[bold green][CHECK PASS][/bold green] ed-mutex-resolver in sync "
                f"(ed-models=={resolved.inputs.ed_models_version}, "
                f"groups={s['declared_groups']}, "
                f"contradictions=0)."
            )
            return 0

        if args.command == "status":
            resolved = _run_pipeline(root)
            diffs = check_artifacts(repo_root=root, resolved=resolved)
            sync_label = (
                "[bold green]IN SYNC[/bold green]"
                if not diffs
                else "[bold yellow]DRIFT[/bold yellow]"
            )
            console.print(
                f"Pipeline: ed-mutex-resolver | "
                f"ed-models=={resolved.inputs.ed_models_version} | "
                f"Status: {sync_label}"
            )
            for k, v in sorted(resolved.summary.items()):
                console.print(f"  {k}: {v}")
            return 0

    except MutexError as exc:
        console.print(f"[bold red][ERROR][/bold red] {exc}", highlight=False)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
