"""Unit tests for ed-data-sync sources.toml registry and adapter dispatch."""

from __future__ import annotations

from pathlib import Path

import pytest
from ed_data_sync.adapters import get_adapter
from ed_data_sync.models import StagingError
from ed_data_sync.registry import load_registry, resolve_origin_uri


def test_load_registry_parses_valid_sources_toml(tmp_path: Path) -> None:
    toml_path = tmp_path / "sources.toml"
    toml_path.write_text(
        """
[staging]
data_root = ".local/data"
manifest_path = ".local/data/manifest.json"
default_retention_count = 3

[sources.corpus_cache]
description = "Raw telemetry"
adapter = "sqlite_backup"
format = "sqlite"
default_origin = "../smoke/corpus.db"
origin_env_var = "TEST_CORPUS_ENV"
required_tables = ["raw_telemetry_events"]
primary_table = "raw_telemetry_events"
timestamp_column = "timestamp"
version_column = "producer_version"
min_producer_version = "1.1.0"
enabled = true
""",
        encoding="utf-8",
    )

    cfg, sources = load_registry(toml_path)
    assert cfg.default_retention_count == 3
    assert "corpus_cache" in sources
    spec = sources["corpus_cache"]
    assert spec.adapter == "sqlite_backup"
    assert spec.format == "sqlite"
    assert spec.required_tables == ("raw_telemetry_events",)


def test_load_registry_rejects_ed_models_source(tmp_path: Path) -> None:
    toml_path = tmp_path / "sources.toml"
    toml_path.write_text(
        """
[sources.ed-models]
adapter = "file_copy"
format = "json"
default_origin = "/tmp/fake"
""",
        encoding="utf-8",
    )
    with pytest.raises(StagingError, match="INV-BND-04"):
        load_registry(toml_path)


def test_get_adapter_rejects_unknown_adapter() -> None:
    with pytest.raises(StagingError, match="Unknown acquisition adapter"):
        get_adapter("nonexistent_adapter")


def test_resolve_origin_uri_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    toml_path = tmp_path / "sources.toml"
    toml_path.write_text(
        """
[sources.corpus_cache]
adapter = "sqlite_backup"
format = "sqlite"
default_origin = "relative/default.db"
origin_env_var = "ED_TEST_ORIGIN"
""",
        encoding="utf-8",
    )
    _, sources = load_registry(toml_path)
    spec = sources["corpus_cache"]

    default_resolved = resolve_origin_uri(spec, repo_root=tmp_path)
    assert default_resolved == str((tmp_path / "relative/default.db").resolve())

    monkeypatch.setenv("ED_TEST_ORIGIN", "/tmp/from_env.db")
    assert resolve_origin_uri(spec, repo_root=tmp_path) == "/tmp/from_env.db"

    assert (
        resolve_origin_uri(spec, repo_root=tmp_path, origin_override="/tmp/override.db")
        == "/tmp/override.db"
    )
