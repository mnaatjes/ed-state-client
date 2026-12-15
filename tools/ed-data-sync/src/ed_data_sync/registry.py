"""Declarative sources.toml loader and origin path resolver (RFC 0003 / SDD 0001)."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from ed_data_sync.models import SourceSpec, StagingConfig, StagingError

VALID_FORMATS: frozenset[str] = frozenset({"sqlite", "json", "jsonl", "json.gz", "jsonl.gz", "csv"})
FORBIDDEN_SOURCE_NAMES: frozenset[str] = frozenset({"ed-models", "ed_models"})


def load_registry(sources_path: Path) -> tuple[StagingConfig, dict[str, SourceSpec]]:
    """Load and validate staging settings and external source specs from sources.toml."""
    if not sources_path.exists():
        raise StagingError(f"Source registry not found: {sources_path}")

    raw = tomllib.loads(sources_path.read_text(encoding="utf-8"))
    staging_raw = raw.get("staging", {})
    staging_cfg = StagingConfig(
        data_root=str(staging_raw.get("data_root", ".local/data")),
        manifest_path=str(staging_raw.get("manifest_path", ".local/data/manifest.json")),
        default_retention_count=int(staging_raw.get("default_retention_count", 5)),
    )

    sources_raw = raw.get("sources", {})
    if not isinstance(sources_raw, dict):
        raise StagingError("sources.toml [sources] section must be a table.")

    specs: dict[str, SourceSpec] = {}
    for name, cfg in sources_raw.items():
        if name in FORBIDDEN_SOURCE_NAMES:
            raise StagingError(
                "INV-BND-04 violation: 'ed-models' must stay in root pyproject.toml, "
                "not sources.toml."
            )
        if not isinstance(cfg, dict):
            raise StagingError(f"Source '{name}' must be a TOML table.")

        fmt = str(cfg.get("format", ""))
        if fmt not in VALID_FORMATS:
            raise StagingError(
                f"Source '{name}' declares unsupported format '{fmt}'. "
                f"Valid formats: {sorted(VALID_FORMATS)}"
            )

        adapter = str(cfg.get("adapter", "")).strip()
        if not adapter:
            raise StagingError(f"Source '{name}' is missing required 'adapter' field.")

        default_origin = str(cfg.get("default_origin", "")).strip()
        if not default_origin:
            raise StagingError(f"Source '{name}' is missing required 'default_origin' field.")

        required_tables = tuple(str(t) for t in cfg.get("required_tables", ()))
        specs[name] = SourceSpec(
            name=name,
            description=str(cfg.get("description", "")),
            adapter=adapter,
            format=fmt,
            default_origin=default_origin,
            origin_env_var=(
                str(cfg["origin_env_var"]) if cfg.get("origin_env_var") is not None else None
            ),
            required_tables=required_tables,
            primary_table=(
                str(cfg["primary_table"]) if cfg.get("primary_table") is not None else None
            ),
            timestamp_column=(
                str(cfg["timestamp_column"]) if cfg.get("timestamp_column") is not None else None
            ),
            version_column=(
                str(cfg["version_column"]) if cfg.get("version_column") is not None else None
            ),
            min_producer_version=(
                str(cfg["min_producer_version"])
                if cfg.get("min_producer_version") is not None
                else None
            ),
            enabled=bool(cfg.get("enabled", True)),
        )

    return staging_cfg, specs


def resolve_origin_uri(
    source: SourceSpec,
    *,
    repo_root: Path,
    origin_override: str | None = None,
) -> str:
    """Resolve effective origin path/URI: CLI override > env var > default_origin."""
    raw_origin = origin_override
    if not raw_origin and source.origin_env_var:
        raw_origin = os.environ.get(source.origin_env_var)
    if not raw_origin:
        raw_origin = source.default_origin

    if raw_origin.startswith(("http://", "https://")):
        return raw_origin

    candidate = Path(raw_origin).expanduser()
    if not candidate.is_absolute():
        candidate = (repo_root / candidate).resolve()
    return str(candidate)
