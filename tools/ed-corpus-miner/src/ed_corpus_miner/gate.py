"""Stage 1: Input gate & manifest provenance verification (RFC 0003 §4.1)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

from ed_corpus_miner.models import (
    MinerConfig,
    MinerError,
    SnapshotEvidence,
    ValidatedInputManifest,
)

CONFIG_REL_PATH = "tools/ed-corpus-miner/rules/miner_config.toml"
MANIFEST_REL_PATH = ".local/data/manifest.json"
HASH_CHUNK_SIZE = 65_536


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(HASH_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def load_miner_config(repo_root: Path) -> MinerConfig:
    """Load and fingerprint Class-2 rules/miner_config.toml."""
    config_path = repo_root / CONFIG_REL_PATH
    if not config_path.exists():
        raise MinerError(f"Missing declarative config: {CONFIG_REL_PATH}")

    raw_bytes = config_path.read_bytes()
    config_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise MinerError(f"Invalid TOML in {CONFIG_REL_PATH}: {exc}") from exc

    filter_cfg = parsed.get("filter")
    if not isinstance(filter_cfg, dict):
        raise MinerError(f"Missing [filter] section in {CONFIG_REL_PATH}")

    source_name = filter_cfg.get("source_name")
    excluded_topics = filter_cfg.get("excluded_topics", [])
    trigger_window = filter_cfg.get("snapshot_trigger_window_sec", 5.0)

    if not isinstance(source_name, str) or not source_name.strip():
        raise MinerError(f"Invalid filter.source_name in {CONFIG_REL_PATH}")
    if not isinstance(excluded_topics, list) or not all(
        isinstance(t, str) for t in excluded_topics
    ):
        raise MinerError(f"Invalid filter.excluded_topics in {CONFIG_REL_PATH}")
    if not isinstance(trigger_window, (int, float)) or float(trigger_window) <= 0:
        raise MinerError(f"Invalid filter.snapshot_trigger_window_sec in {CONFIG_REL_PATH}")

    return MinerConfig(
        source_name=source_name.strip(),
        excluded_topics=tuple(sorted(excluded_topics)),
        snapshot_trigger_window_sec=float(trigger_window),
        config_sha256=config_sha256,
        config_rel_path=CONFIG_REL_PATH,
    )


def _load_manifest_dict(repo_root: Path) -> dict[str, Any]:
    manifest_path = repo_root / MANIFEST_REL_PATH
    if not manifest_path.exists():
        raise MinerError(
            f"Missing staging manifest: {MANIFEST_REL_PATH}. "
            "Run `uv run ed-data-sync pull --source corpus_cache` first."
        )
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MinerError(f"Invalid JSON in {MANIFEST_REL_PATH}: {exc}") from exc
    if not isinstance(data, dict):
        raise MinerError(f"Staging manifest {MANIFEST_REL_PATH} must be a JSON object.")
    return data


def has_local_snapshot(repo_root: Path, snapshot_id: str) -> bool:
    """Return True iff .local/data/manifest.json contains snapshot_id and its file exists."""
    manifest_path = repo_root / MANIFEST_REL_PATH
    if not manifest_path.exists():
        return False
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    snapshots = data.get("snapshots", [])
    if not isinstance(snapshots, list):
        return False
    for rec in snapshots:
        if isinstance(rec, dict) and rec.get("snapshot_id") == snapshot_id:
            rel = rec.get("relative_path")
            if isinstance(rel, str):
                return (repo_root / ".local" / "data" / rel).is_file()
    return False


def validate_inputs(
    *,
    repo_root: Path,
    snapshot_id: str | None = None,
) -> ValidatedInputManifest:
    """Stage 1 Gate: resolve snapshot in manifest, verify sha256, strip local-only fields."""
    config = load_miner_config(repo_root)
    manifest_data = _load_manifest_dict(repo_root)

    target_id = snapshot_id
    if target_id is None:
        active = manifest_data.get("active", {})
        if isinstance(active, dict):
            raw_active = active.get(config.source_name)
            if isinstance(raw_active, str) and raw_active.strip():
                target_id = raw_active.strip()

    if not target_id:
        raise MinerError(
            f"No active snapshot registered for source '{config.source_name}' in "
            f"{MANIFEST_REL_PATH}. Run `uv run ed-data-sync pull --source {config.source_name}`."
        )

    snapshots = manifest_data.get("snapshots", [])
    if not isinstance(snapshots, list):
        raise MinerError(f"Invalid 'snapshots' list in {MANIFEST_REL_PATH}.")

    record: dict[str, Any] | None = None
    for entry in snapshots:
        if isinstance(entry, dict) and entry.get("snapshot_id") == target_id:
            record = entry
            break

    if record is None:
        raise MinerError(f"Snapshot '{target_id}' not found in {MANIFEST_REL_PATH}.")

    if record.get("source") != config.source_name:
        raise MinerError(
            f"Snapshot '{target_id}' belongs to source '{record.get('source')}', "
            f"expected '{config.source_name}'."
        )

    rel_path = record.get("relative_path")
    if not isinstance(rel_path, str) or not rel_path:
        raise MinerError(f"Snapshot '{target_id}' is missing 'relative_path' in manifest.")

    snapshot_path = (repo_root / ".local" / "data" / rel_path).resolve()
    staging_root = (repo_root / ".local" / "data").resolve()
    try:
        snapshot_path.relative_to(staging_root)
    except ValueError as exc:
        raise MinerError(f"Snapshot path '{rel_path}' escapes .local/data/ staging root.") from exc

    if not snapshot_path.is_file():
        raise MinerError(f"Staged snapshot file missing on disk: .local/data/{rel_path}")

    expected_sha = str(record.get("sha256", ""))
    actual_sha = _sha256_file(snapshot_path)
    if not expected_sha or actual_sha != expected_sha:
        raise MinerError(
            f"SHA-256 mismatch for snapshot '{target_id}': "
            f"expected {expected_sha[:12]}..., got {actual_sha[:12]}..."
        )

    raw_versions = record.get("producer_versions", [])
    producer_versions = tuple(sorted(str(v) for v in raw_versions))

    min_ts = record.get("min_timestamp_utc")
    max_ts = record.get("max_timestamp_utc")

    evidence = SnapshotEvidence(
        snapshot_id=str(record["snapshot_id"]),
        source=str(record["source"]),
        adapter=str(record["adapter"]),
        format=str(record["format"]),
        sha256=actual_sha,
        row_count=int(record["row_count"]),
        producer_versions=producer_versions,
        min_timestamp_utc=str(min_ts) if min_ts is not None else None,
        max_timestamp_utc=str(max_ts) if max_ts is not None else None,
    )

    return ValidatedInputManifest(
        evidence=evidence,
        snapshot_path=snapshot_path,
        config=config,
    )
