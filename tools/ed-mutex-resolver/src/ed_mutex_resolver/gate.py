"""Stage 1: Input gate, version lock, fingerprinting, and spec validation (SDD 0005)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

from ed_mutex_resolver.models import MutexError, MutexGroupSpec, ValidatedInputs

SCHEMA_CATALOG_REL = "data/derived/ed_schema_catalog/schema_catalog.json"
EMPIRICAL_PROFILE_REL = "data/derived/ed_corpus_miner/empirical_profile.json"
SPECS_REL = "tools/ed-mutex-resolver/rules/mutex_specs.toml"
VALID_BITMASKS: frozenset[str] = frozenset({"StatusFlags", "StatusFlags2"})


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pinned_ed_models_version(repo_root: Path) -> str:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.exists():
        raise MutexError("Missing root pyproject.toml")
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    ed_models_src = sources.get("ed-models")
    if not isinstance(ed_models_src, dict):
        raise MutexError("Missing [tool.uv.sources.ed-models] pin in root pyproject.toml")
    rev = ed_models_src.get("rev") or ed_models_src.get("tag")
    if not isinstance(rev, str) or not rev.strip():
        raise MutexError("Missing rev/tag under [tool.uv.sources.ed-models] in pyproject.toml")
    return rev.strip().lstrip("v")


def _load_json_object(path: Path, rel_label: str) -> tuple[dict[str, Any], str]:
    if not path.exists():
        raise MutexError(f"Missing required Layer 1 artifact: {rel_label}")
    raw_bytes = path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise MutexError(f"Invalid JSON in {rel_label}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise MutexError(f"{rel_label} root must be a JSON object.")
    return parsed, digest


def _load_mutex_specs(repo_root: Path) -> tuple[tuple[MutexGroupSpec, ...], str]:
    specs_path = repo_root / SPECS_REL
    if not specs_path.exists():
        raise MutexError(f"Missing declarative rules file: {SPECS_REL}")
    raw_bytes = specs_path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise MutexError(f"Invalid TOML in {SPECS_REL}: {exc}") from exc

    groups_table = parsed.get("groups")
    if not isinstance(groups_table, dict) or not groups_table:
        raise MutexError(f"Missing or empty [groups] table in {SPECS_REL}")

    specs: list[MutexGroupSpec] = []
    for group_name, cfg in sorted(groups_table.items()):
        if not isinstance(group_name, str) or not isinstance(cfg, dict):
            raise MutexError(f"Invalid group entry '{group_name}' in {SPECS_REL}")
        bitmask = cfg.get("bitmask")
        if not isinstance(bitmask, str) or bitmask not in VALID_BITMASKS:
            raise MutexError(
                f"Group '{group_name}' has invalid bitmask={bitmask!r} "
                f"(expected one of {sorted(VALID_BITMASKS)})."
            )
        description = cfg.get("description", "")
        if not isinstance(description, str):
            raise MutexError(f"Group '{group_name}' description must be a string.")
        raw_flags = cfg.get("flags")
        if (
            not isinstance(raw_flags, list)
            or len(raw_flags) < 2
            or not all(isinstance(f, str) and f.strip() for f in raw_flags)
        ):
            raise MutexError(f"Group '{group_name}' must declare at least 2 valid flag names.")
        if len(set(raw_flags)) != len(raw_flags):
            raise MutexError(f"Group '{group_name}' contains duplicate flag names.")
        specs.append(
            MutexGroupSpec(
                name=group_name,
                bitmask=bitmask,
                description=description.strip(),
                flags=tuple(raw_flags),
            )
        )

    return tuple(specs), digest


def validate_inputs(*, repo_root: Path) -> ValidatedInputs:
    """Stage 1 Gate: verify version lock, fingerprint inputs, validate specs, carry evidence."""
    pinned_ver = _read_pinned_ed_models_version(repo_root)

    schema_env, schema_sha = _load_json_object(repo_root / SCHEMA_CATALOG_REL, SCHEMA_CATALOG_REL)
    empirical_env, empirical_sha = _load_json_object(
        repo_root / EMPIRICAL_PROFILE_REL, EMPIRICAL_PROFILE_REL
    )
    specs, specs_sha = _load_mutex_specs(repo_root)

    schema_ver = schema_env.get("upstream_versions", {}).get("ed-models")
    if schema_ver != pinned_ver:
        raise MutexError(
            f"Version skew: root pyproject.toml pins ed-models=={pinned_ver}, "
            f"but {SCHEMA_CATALOG_REL} was built for ed-models=={schema_ver!r}."
        )

    source_evidence = empirical_env.get("source_evidence")
    if not isinstance(source_evidence, dict) or "corpus_cache" not in source_evidence:
        raise MutexError(
            f"{EMPIRICAL_PROFILE_REL} is missing required source_evidence.corpus_cache provenance."
        )

    raw_producers = empirical_env.get("upstream_versions", {}).get("telemetry_producer", [])
    producer_versions = tuple(sorted(str(v) for v in raw_producers))

    schema_payload = schema_env.get("payload")
    empirical_payload = empirical_env.get("payload")
    if not isinstance(schema_payload, dict) or not isinstance(empirical_payload, dict):
        raise MutexError("Layer 1 artifacts must contain object 'payload' fields.")

    input_fingerprints = {
        EMPIRICAL_PROFILE_REL: f"sha256:{empirical_sha}",
        SCHEMA_CATALOG_REL: f"sha256:{schema_sha}",
        SPECS_REL: f"sha256:{specs_sha}",
    }

    return ValidatedInputs(
        ed_models_version=pinned_ver,
        telemetry_producer_versions=producer_versions,
        input_fingerprints=input_fingerprints,
        source_evidence=dict(source_evidence),
        schema_payload=schema_payload,
        empirical_payload=empirical_payload,
        specs=specs,
    )
