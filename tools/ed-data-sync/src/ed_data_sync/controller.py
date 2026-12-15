"""StagingController orchestrating gitignore gates, pull, select, verify, and prune."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from ed_data_sync.adapters import get_adapter
from ed_data_sync.manifest import (
    build_snapshot_filename,
    build_snapshot_id,
    compute_sha256,
    load_manifest,
    prune_snapshots,
    save_manifest_atomic,
    set_readonly_0444,
    verify_staging_tree,
)
from ed_data_sync.models import Manifest, SnapshotRecord, SourceSpec, StagingConfig, StagingError
from ed_data_sync.registry import load_registry, resolve_origin_uri


class StagingController:
    """Central controller managing immutable local snapshots under .local/data/."""

    def __init__(self, *, repo_root: Path, sources_path: Path) -> None:
        self.repo_root = repo_root.resolve()
        self.sources_path = sources_path.resolve()
        self.config: StagingConfig
        self.sources: dict[str, SourceSpec]
        self.config, self.sources = load_registry(self.sources_path)
        self.data_root = (self.repo_root / self.config.data_root).resolve()
        self.manifest_path = (self.repo_root / self.config.manifest_path).resolve()

    def assert_gitignore_gate(self) -> None:
        """INV-STG-01/02: Verify .local/data is ignored by Git before writing any byte."""
        if not (self.repo_root / ".git").exists():
            return
        res = subprocess.run(
            ["git", "check-ignore", "-q", self.config.data_root],
            cwd=self.repo_root,
            check=False,
        )
        if res.returncode != 0:
            raise StagingError(
                f"INV-STG-01 gate failed: '{self.config.data_root}' is NOT gitignored in "
                f"{self.repo_root}. Add '.local/' to .gitignore before pulling snapshots."
            )

    def pull(
        self,
        *,
        source_name: str,
        origin_override: str | None = None,
    ) -> SnapshotRecord:
        """Pull one registered source into an immutable snapshot and update manifest.json."""
        self.assert_gitignore_gate()

        spec = self.sources.get(source_name)
        if spec is None:
            available = ", ".join(sorted(self.sources.keys()))
            raise StagingError(f"Unknown source '{source_name}'. Registered sources: [{available}]")

        adapter = get_adapter(spec.adapter)
        origin_uri = resolve_origin_uri(
            spec,
            repo_root=self.repo_root,
            origin_override=origin_override,
        )

        source_dir = self.data_root / "snapshots" / spec.name
        source_dir.mkdir(parents=True, exist_ok=True)
        (self.data_root / "cache").mkdir(parents=True, exist_ok=True)

        pulled_at_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        tmp_path = source_dir / f".pull_{spec.name}_{pulled_at_iso.replace(':', '')}.tmp"

        try:
            meta = adapter.acquire(spec, origin_uri, tmp_path)
            sha256_hex = compute_sha256(tmp_path)
            size_bytes = tmp_path.stat().st_size

            filename = build_snapshot_filename(
                pulled_at_iso=pulled_at_iso,
                producer_versions=meta.producer_versions,
                sha256_hex=sha256_hex,
                fmt=spec.format,
            )
            final_path = source_dir / filename
            snapshot_id = build_snapshot_id(
                source_name=spec.name,
                pulled_at_iso=pulled_at_iso,
                sha256_hex=sha256_hex,
            )

            set_readonly_0444(tmp_path)
            tmp_path.replace(final_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

        record = SnapshotRecord(
            snapshot_id=snapshot_id,
            source=spec.name,
            adapter=spec.adapter,
            format=spec.format,
            sha256=sha256_hex,
            row_count=meta.row_count,
            producer_versions=meta.producer_versions,
            min_timestamp_utc=meta.min_timestamp_utc,
            max_timestamp_utc=meta.max_timestamp_utc,
            size_bytes=size_bytes,
            origin_uri=origin_uri,
            relative_path=final_path.relative_to(self.data_root).as_posix(),
            pulled_at_utc=pulled_at_iso,
            etag=meta.etag,
        )

        manifest = load_manifest(self.manifest_path)
        updated_active = dict(manifest.active)
        updated_active[spec.name] = snapshot_id
        updated_snaps = tuple(s for s in manifest.snapshots if s.snapshot_id != snapshot_id) + (
            record,
        )
        save_manifest_atomic(
            self.manifest_path,
            Manifest(
                manifest_version=manifest.manifest_version,
                active=updated_active,
                snapshots=updated_snaps,
            ),
        )
        return record

    def pull_all_enabled(self) -> list[SnapshotRecord]:
        """Pull all sources marked enabled=true in sources.toml."""
        enabled_names = [name for name, spec in sorted(self.sources.items()) if spec.enabled]
        if not enabled_names:
            raise StagingError("No enabled sources found in sources.toml.")
        return [self.pull(source_name=name) for name in enabled_names]

    def list_snapshots(
        self, *, source_filter: str | None = None
    ) -> tuple[Manifest, list[SnapshotRecord]]:
        """Return current manifest and filtered snapshot records."""
        manifest = load_manifest(self.manifest_path)
        records = [
            snap
            for snap in manifest.snapshots
            if source_filter is None or snap.source == source_filter
        ]
        return manifest, records

    def select_snapshot(self, snapshot_id: str) -> SnapshotRecord:
        """Pin snapshot_id as the active snapshot for its source."""
        manifest = load_manifest(self.manifest_path)
        target = next((s for s in manifest.snapshots if s.snapshot_id == snapshot_id), None)
        if target is None:
            raise StagingError(f"Snapshot '{snapshot_id}' not found in {self.manifest_path}")

        updated_active = dict(manifest.active)
        updated_active[target.source] = target.snapshot_id
        save_manifest_atomic(
            self.manifest_path,
            Manifest(
                manifest_version=manifest.manifest_version,
                active=updated_active,
                snapshots=manifest.snapshots,
            ),
        )
        return target

    def verify(self) -> list[str]:
        """Run gitignore gate + full INV-TOP-02 / sha256 / 0o444 verification."""
        errors: list[str] = []
        try:
            self.assert_gitignore_gate()
        except StagingError as exc:
            errors.append(str(exc))

        errors.extend(
            verify_staging_tree(
                data_root=self.data_root,
                manifest_path=self.manifest_path,
                registered_sources=set(self.sources.keys()),
            )
        )
        return errors

    def prune(
        self,
        *,
        keep: int | None = None,
        source_filter: str | None = None,
    ) -> list[SnapshotRecord]:
        """Prune oldest superseded snapshots beyond retention count (never active)."""
        retention = keep if keep is not None else self.config.default_retention_count
        manifest = load_manifest(self.manifest_path)
        new_manifest, removed = prune_snapshots(
            data_root=self.data_root,
            manifest=manifest,
            keep=retention,
            source_filter=source_filter,
        )
        if removed:
            save_manifest_atomic(self.manifest_path, new_manifest)
        return removed
