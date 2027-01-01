"""Stage 0: CLI entrypoint for Layer 3 (`uv run ed-reducer-compile build|check|status`)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console

from ed_reducer_compiler.extractors.registry_loader import load_registry
from ed_reducer_compiler.gate import validate_inputs
from ed_reducer_compiler.models import CompiledSuite, ReducerCompileError
from ed_reducer_compiler.resolvers.spec_validator import resolve_reducers
from ed_reducer_compiler.synthesizer import check_artifacts, write_artifacts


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


def _run_pipeline(repo_root: Path) -> CompiledSuite:
    inputs = validate_inputs(repo_root=repo_root)
    extracted = load_registry(inputs)
    return resolve_reducers(extracted)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-reducer-compile",
        description="Layer 3: Declarative YAML reducer registry compiler.",
    )
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser(
        "build",
        help="Compile rules/reducers/*.yaml into src/ed_state_client/_generated/reducers/.",
    )
    build_p.add_argument(
        "--allow-main",
        action="store_true",
        help="Override INV-RED-04 / INV-UNI-06 non-main branch guard (not recommended).",
    )
    sub.add_parser("check", help="100% offline CI drift & orphan gate verifying compiled code.")
    sub.add_parser("status", help="Display compiled reducer counts and sync status.")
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
                raise ReducerCompileError(
                    "INV-RED-04 / INV-UNI-06 violation: refusing to run `build` on branch 'main'. "
                    "Checkout a feature branch or pass --allow-main."
                )
            suite = _run_pipeline(root)
            written = write_artifacts(repo_root=root, suite=suite)
            s = suite.summary
            console.print(
                f"[bold green][COMPILED][/bold green] ed-models=={suite.inputs.ed_models_version} "
                f"reducers={s['compiled_reducers']} "
                f"fields={s['total_slice_fields']} "
                f"branches={s['total_event_branches']}"
            )
            for p in written:
                console.print(f"  {p.relative_to(root).as_posix()}")
            return 0

        if args.command == "check":
            suite = _run_pipeline(root)
            diffs = check_artifacts(repo_root=root, suite=suite)
            if diffs:
                for diff in diffs:
                    console.print(f"[bold red][DRIFT][/bold red] {diff}", highlight=False)
                return 1
            s = suite.summary
            console.print(
                f"[bold green][CHECK PASS][/bold green] ed-reducer-compiler in sync "
                f"(ed-models=={suite.inputs.ed_models_version}, "
                f"reducers={s['compiled_reducers']}, "
                f"branches={s['total_event_branches']})."
            )
            return 0

        if args.command == "status":
            suite = _run_pipeline(root)
            diffs = check_artifacts(repo_root=root, suite=suite)
            sync_label = (
                "[bold green]IN SYNC[/bold green]"
                if not diffs
                else "[bold yellow]DRIFT[/bold yellow]"
            )
            console.print(
                f"Tool: ed-reducer-compiler | "
                f"ed-models=={suite.inputs.ed_models_version} | "
                f"Status: {sync_label}"
            )
            for k, v in sorted(suite.summary.items()):
                console.print(f"  {k}: {v}")
            return 0

    except ReducerCompileError as exc:
        console.print(f"[bold red][ERROR][/bold red] {exc}", highlight=False)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
