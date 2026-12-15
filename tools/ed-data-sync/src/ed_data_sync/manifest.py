"""Manifest I/O, SHA-256 hashing, chmod 444 immutability, and tree verification."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from ed_data_sync.models import Manifest, SnapshotRecord, StagingError

ALLOWED_DATA_ROOT_ENTRIES: frozenset[str] = frozenset({"manifest.json", "snapshots", "cache"})
FORMAT_EXTENSIONS: dict[str, str] = {
    "sqlite": ".db",
    "json": ".json",
    "jsonl": ".jsonl",
    "json.gz": ".json.gz",
    "jsonl.gz": ".jsonl.gz",
    "csv": ".csv",
}


def compute_sha256(file_path: Path) -> str:
    """Compute streaming SHA-256 hex digest of file_path."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def set_readonly_0444(file_path: Path) -> None:
    """Enforce read-only 0o444 permissions on a staged immutable snapshot."""
    os.chmod(file_path, 0o444)


def is_readonly_0444(file_path: Path) -> bool:
    """Check whether file_path has exact 0o444 permission bits."""
    mode = stat.S_IMODE(file_path.stat().st_mode)
    return mode == 0o444


def load_manifest(manifest_path: Path) -> Manifest:
    """Load manifest.json or return an empty Manifest if it does not exist yet."""
    if not manifest_path.exists():
        return Manifest.empty()
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StagingError(f"Failed to parse manifest {manifest_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise StagingError(f"Manifest root must be a JSON object: {manifest_path}")
    return Manifest.from_dict(raw)


def save_manifest_atomic(manifest_path: Path, manifest: Manifest) -> None:
    """Atomically write manifest.json with canonical key sorting."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = manifest_path.with_name(f".{manifest_path.name}.tmp")
    payload = json.dumps(manifest.to_dict(), indent=2, sort_keys=True) + "\n"
    tmp_path.write_text(payload, encoding="utf-8")
    tmp_path.replace(manifest_path)


def build_snapshot_filename(
    *,
    pulled_at_iso: str,
    producer_versions: tuple[str, ...],
    sha256_hex: str,
    fmt: str,
) -> str:
    """Construct canonical immutable snapshot filename."""
    ts_part = pulled_at_iso.replace(":", "")
    sha8 = sha256_hex[:8]
    ext = FORMAT_EXTENSIONS.get(fmt, f".{fmt}")
    if producer_versions:
        ver_tag = producer_versions[-1].replace("/", "_")
        return f"{ts_part}_v{ver_tag}_{sha8}{ext}"
    return f"{ts_part}_{sha8}{ext}"


def build_snapshot_id(*, source_name: str, pulled_at_iso: str, sha256_hex: str) -> str:
    """Construct unique immutable snapshot identifier."""
    ts_compact = pulled_at_iso.replace("-", "").replace(":", "")
    return f"{source_name}_{ts_compact}_{sha256_hex[:8]}"


def verify_staging_tree(
    *,
    data_root: Path,
    manifest_path: Path,
    registered_sources: set[str],
) -> list[str]:
    """Audit .local/data/ for INV-TOP-02 hygiene, sha256 integrity, and 0o444 immutability."""
    errors: list[str] = []
    if not data_root.exists():
        return errors

    for entry in sorted(data_root.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.name not in ALLOWED_DATA_ROOT_ENTRIES:
            errors.append(
                f"Unexpected entry in {data_root}: '{entry.name}' "
                f"(allowed: {sorted(ALLOWED_DATA_ROOT_ENTRIES)})"
            )

    manifest = load_manifest(manifest_path)
    registered_rel_paths: dict[str, SnapshotRecord] = {
        snap.relative_path: snap for snap in manifest.snapshots
    }

    snapshots_root = data_root / "snapshots"
    if snapshots_root.exists():
        for src_dir in sorted(snapshots_root.iterdir()):
            if src_dir.name.startswith("."):
                continue
            if not src_dir.is_dir():
                errors.append(f"Stray file in snapshots/: {src_dir.name}")
                continue
            if src_dir.name not in registered_sources:
                errors.append(f"Unregistered source directory in snapshots/: '{src_dir.name}'")
            for snap_file in sorted(src_dir.iterdir()):
                if snap_file.name.startswith("."):
                    continue
                rel = snap_file.relative_to(data_root).as_posix()
                if rel not in registered_rel_paths:
                    errors.append(f"Orphan unregistered snapshot file: {rel}")

    for snap in manifest.snapshots:
        full_path = data_root / snap.relative_path
        if not full_path.exists():
            errors.append(f"Missing snapshot file on disk: {snap.relative_path}")
            continue
        if not is_readonly_0444(full_path):
            errors.append(f"Snapshot is not read-only (0o444): {snap.relative_path}")
        actual_sha = compute_sha256(full_path)
        if actual_sha != snap.sha256:
            errors.append(
                f"SHA-256 mismatch for {snap.snapshot_id}: "
                f"expected={snap.sha256[:12]} actual={actual_sha[:12]}"
            )

    known_ids = {s.snapshot_id for s in manifest.snapshots}
    for src_name, active_id in manifest.active.items():
        if active_id not in known_ids:
            errors.append(
                f"Active snapshot '{active_id}' for source '{src_name}' not found in manifest"
            )

    return errors


def prune_snapshots(
    *,
    data_root: Path,
    manifest: Manifest,
    keep: int,
    source_filter: str | None = None,
) -> tuple[Manifest, list[SnapshotRecord]]:
    """Remove oldest superseded snapshots beyond `keep` per source (never deleting active)."""
    if keep < 1:
        raise StagingError("--keep must be >= 1")

    by_source: dict[str, list[SnapshotRecord]] = {}
    for snap in manifest.snapshots:
        by_source.setdefault(snap.source, []).append(snap)

    kept: list[SnapshotRecord] = []
    removed: list[SnapshotRecord] = []

    for src_name, records in sorted(by_source.items()):
        if source_filter is not None and src_name != source_filter:
            kept.extend(records)
            continue

        active_id = manifest.active.get(src_name)
        ordered = [
            rec
            for _, rec in sorted(
                enumerate(records),
                key=lambda item: (item[1].pulled_at_utc, item[0]),
                reverse=True,
            )
        ]
        keep_ids: set[str] = {r.snapshot_id for r in ordered[:keep]}
        if active_id is not None:
            keep_ids.add(active_id)

        for rec in records:
            if rec.snapshot_id in keep_ids:
                kept.append(rec)
            else:
                full_path = data_root / rec.relative_path
                if full_path.exists():
                    os.chmod(full_path, 0o644)
                    full_path.unlink()
                removed.append(rec)

    new_manifest = Manifest(
        manifest_version=manifest.manifest_version,
        active=dict(manifest.active),
        snapshots=tuple(kept),
    )
    return new_manifest, removed
