"""Formal CLI entrypoint for ed-data-sync (`uv run ed-data-sync <subcommand>`)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console
from rich.table import Table

from ed_data_sync.controller import StagingController
from ed_data_sync.models import StagingError


def _find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "tools" / "ed-data-sync" / "sources.toml").exists():
            return parent
    return Path.cwd()


def _format_bytes(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.2f} MB"
    if size >= 1024:
        return f"{size / 1024:.2f} KB"
    return f"{size} B"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-data-sync",
        description="Staging and snapshot acquisition controller for ed-state-client (RFC 0003).",
    )
    parser.add_argument("-V", "--version", action="version", version="%(prog)s 0.1.0")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    parser.add_argument(
        "--sources",
        type=Path,
        default=None,
        help="Path to sources.toml (default: tools/ed-data-sync/sources.toml)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    pull_p = sub.add_parser("pull", help="Pull immutable snapshot(s) from external source(s).")
    pull_group = pull_p.add_mutually_exclusive_group(required=True)
    pull_group.add_argument("--source", type=str, help="Registered source name in sources.toml")
    pull_group.add_argument("--all", action="store_true", help="Pull all enabled sources")
    pull_p.add_argument(
        "--origin",
        type=str,
        default=None,
        help="Optional explicit origin path/URI override (only with --source)",
    )

    list_p = sub.add_parser("list", help="List all registered local snapshots in manifest.json.")
    list_p.add_argument("--source", type=str, default=None, help="Filter by source name")

    sel_p = sub.add_parser("select", help="Pin a historical snapshot ID as active.")
    sel_p.add_argument("snapshot_id", type=str, help="Snapshot ID from `ed-data-sync list`")

    sub.add_parser(
        "verify", help="Verify .gitignore gate, sha256 digests, 0o444 bits, and hygiene."
    )

    prune_p = sub.add_parser("prune", help="Prune oldest superseded local snapshots.")
    prune_p.add_argument("--keep", type=int, default=None, help="Number of snapshots to retain")
    prune_p.add_argument("--source", type=str, default=None, help="Filter by source name")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    console = Console()

    repo_root = _find_repo_root()
    sources_path = args.sources or (repo_root / "tools" / "ed-data-sync" / "sources.toml")

    try:
        ctrl = StagingController(repo_root=repo_root, sources_path=sources_path)

        if args.command == "pull":
            if args.all:
                if args.origin:
                    raise StagingError("--origin cannot be combined with --all")
                pulled = ctrl.pull_all_enabled()
            else:
                pulled = [ctrl.pull(source_name=args.source, origin_override=args.origin)]

            for rec in pulled:
                vers = ",".join(rec.producer_versions) or "none"
                console.print(
                    f"[bold green][PULLED][/bold green] [bold]{rec.snapshot_id}[/bold] "
                    f"source=[cyan]{rec.source}[/cyan] format={rec.format} "
                    f"rows={rec.row_count} versions={vers} "
                    f"size={_format_bytes(rec.size_bytes)} sha256={rec.sha256[:12]}"
                )
            return 0

        if args.command == "list":
            manifest, records = ctrl.list_snapshots(source_filter=args.source)
            if not records:
                console.print("[dim]No staged snapshots found in .local/data/manifest.json.[/dim]")
                return 0

            table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 0), header_style="dim")
            table.add_column("ACTIVE", no_wrap=True)
            table.add_column("SNAPSHOT ID", style="bold white", no_wrap=True)
            table.add_column("SOURCE", style="cyan", no_wrap=True)
            table.add_column("FMT", no_wrap=True)
            table.add_column("ROWS", justify="right")
            table.add_column("VERSIONS")
            table.add_column("SIZE", justify="right")
            table.add_column("SHA256", style="dim")

            total_bytes = 0
            for rec in records:
                is_active = manifest.active.get(rec.source) == rec.snapshot_id
                total_bytes += rec.size_bytes
                table.add_row(
                    "[bold green]*[/bold green]" if is_active else "",
                    rec.snapshot_id,
                    rec.source,
                    rec.format,
                    str(rec.row_count) if rec.row_count is not None else "-",
                    ",".join(rec.producer_versions) or "-",
                    _format_bytes(rec.size_bytes),
                    rec.sha256[:12],
                )
            console.print(table)
            console.print(
                f"\n[dim]Total snapshots: {len(records)} | "
                f"Disk usage: {_format_bytes(total_bytes)}[/dim]"
            )
            return 0

        if args.command == "select":
            rec = ctrl.select_snapshot(args.snapshot_id)
            console.print(
                f"[bold green][ACTIVE][/bold green] source=[cyan]{rec.source}[/cyan] -> "
                f"[bold]{rec.snapshot_id}[/bold]"
            )
            return 0

        if args.command == "verify":
            errors = ctrl.verify()
            if errors:
                for err in errors:
                    console.print(f"[bold red][FAIL][/bold red] {err}")
                return 1
            console.print(
                "[bold green][VERIFY PASS][/bold green] .local/data/ hygiene, "
                "sha256 digests, 0o444 permissions, and .gitignore gate verified."
            )
            return 0

        if args.command == "prune":
            removed = ctrl.prune(keep=args.keep, source_filter=args.source)
            console.print(f"[bold green][PRUNED][/bold green] Removed {len(removed)} snapshot(s).")
            return 0

    except StagingError as exc:
        console.print(f"[bold red][ERROR][/bold red] {exc}", highlight=False)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
