"""Stage 0: Formal CLI entrypoint for Pipeline 1 (`uv run ed-schema-catalog build|check|status`)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console

from ed_schema_catalog.extractors.schema_inspector import inspect_ed_models
from ed_schema_catalog.gate import validate_inputs
from ed_schema_catalog.models import CatalogError, ResolvedCatalog
from ed_schema_catalog.resolvers.catalog_resolver import resolve_catalog
from ed_schema_catalog.synthesizer import check_artifacts, write_artifacts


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


def _run_pipeline(repo_root: Path) -> ResolvedCatalog:
    manifest = validate_inputs(repo_root=repo_root)
    extracted = inspect_ed_models(manifest)
    return resolve_catalog(extracted)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-schema-catalog",
        description="Pipeline 1: Static schema & structural catalog generator over ed-models.",
    )
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="Generate schema_catalog.json and Markdown reference.")
    build_p.add_argument(
        "--allow-main",
        action="store_true",
        help="Override INV-UNI-06 non-main branch guard (not recommended).",
    )
    sub.add_parser("check", help="Read-only CI drift gate verifying committed artifacts match.")
    sub.add_parser("status", help="Display ed-models version lock, counts, and sync status.")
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
                raise CatalogError(
                    "INV-UNI-06 violation: refusing to run `build` on branch 'main'. "
                    "Checkout a feature/chore branch or pass --allow-main."
                )
            resolved = _run_pipeline(root)
            json_path, md_path = write_artifacts(repo_root=root, resolved=resolved)
            ver = resolved.manifest.ed_models_version
            console.print(
                f"[bold green][BUILT][/bold green] ed-models=={ver} "
                f"models={resolved.summary['total_models']} "
                f"props={resolved.summary['unique_properties']} "
                f"flags={resolved.summary['status_flags_bits']}+"
                f"{resolved.summary['status_flags2_bits']}"
            )
            console.print(f"  JSON:     {json_path.relative_to(root).as_posix()}")
            console.print(f"  Markdown: {md_path.relative_to(root).as_posix()}")
            return 0

        if args.command == "check":
            resolved = _run_pipeline(root)
            diffs = check_artifacts(repo_root=root, resolved=resolved)
            if diffs:
                for diff in diffs:
                    console.print(f"[bold red][DRIFT][/bold red] {diff}", highlight=False)
                return 1
            console.print(
                f"[bold green][CHECK PASS][/bold green] ed-schema-catalog in sync "
                f"(ed-models=={resolved.manifest.ed_models_version}, "
                f"models={resolved.summary['total_models']}, "
                f"props={resolved.summary['unique_properties']})."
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
                f"Pipeline: ed-schema-catalog | ed-models=={resolved.manifest.ed_models_version} | "
                f"Status: {sync_label}"
            )
            for k, v in sorted(resolved.summary.items()):
                console.print(f"  {k}: {v}")
            return 0

    except CatalogError as exc:
        console.print(f"[bold red][ERROR][/bold red] {exc}", highlight=False)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
