"""Stage 1: Input gate, version lock, fingerprinting, and lineage carry-over (SDD 0004)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

from ed_fidelity_matrix.models import FidelityError, OverrideRules, ValidatedInputs

SCHEMA_CATALOG_REL = "data/derived/ed_schema_catalog/schema_catalog.json"
EMPIRICAL_PROFILE_REL = "data/derived/ed_corpus_miner/empirical_profile.json"
OVERRIDES_REL = "tools/ed-fidelity-matrix/rules/overrides.toml"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pinned_ed_models_version(repo_root: Path) -> str:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.exists():
        raise FidelityError("Missing root pyproject.toml")
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    ed_models_src = sources.get("ed-models")
    if not isinstance(ed_models_src, dict):
        raise FidelityError("Missing [tool.uv.sources.ed-models] pin in root pyproject.toml")
    rev = ed_models_src.get("rev") or ed_models_src.get("tag")
    if not isinstance(rev, str) or not rev.strip():
        raise FidelityError("Missing rev/tag under [tool.uv.sources.ed-models] in pyproject.toml")
    return rev.strip().lstrip("v")


def _load_json_object(path: Path, rel_label: str) -> tuple[dict[str, Any], str]:
    if not path.exists():
        raise FidelityError(f"Missing required Layer 1 artifact: {rel_label}")
    raw_bytes = path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise FidelityError(f"Invalid JSON in {rel_label}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise FidelityError(f"{rel_label} root must be a JSON object.")
    return parsed, digest


def _load_override_rules(repo_root: Path) -> tuple[OverrideRules, str]:
    overrides_path = repo_root / OVERRIDES_REL
    if not overrides_path.exists():
        raise FidelityError(f"Missing declarative rules file: {OVERRIDES_REL}")
    raw_bytes = overrides_path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise FidelityError(f"Invalid TOML in {OVERRIDES_REL}: {exc}") from exc

    ignored_section = parsed.get("ignored_properties", {})
    ignored_names = ignored_section.get("names", []) if isinstance(ignored_section, dict) else []
    if not isinstance(ignored_names, list) or not all(isinstance(n, str) for n in ignored_names):
        raise FidelityError(f"Invalid [ignored_properties].names in {OVERRIDES_REL}")

    aliases_section = parsed.get("property_aliases", {})
    if not isinstance(aliases_section, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in aliases_section.items()
    ):
        raise FidelityError(f"Invalid [property_aliases] table in {OVERRIDES_REL}")

    overrides_section = parsed.get("primary_overrides", {})
    if not isinstance(overrides_section, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in overrides_section.items()
    ):
        raise FidelityError(f"Invalid [primary_overrides] table in {OVERRIDES_REL}")

    mapped_section = parsed.get("mapped_state_paths", {})
    if not isinstance(mapped_section, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in mapped_section.items()
    ):
        raise FidelityError(f"Invalid [mapped_state_paths] table in {OVERRIDES_REL}")

    return (
        OverrideRules(
            ignored_properties=frozenset(ignored_names),
            property_aliases=dict(sorted(aliases_section.items())),
            primary_overrides=dict(sorted(overrides_section.items())),
            mapped_state_paths=dict(sorted(mapped_section.items())),
        ),
        digest,
    )


def validate_inputs(*, repo_root: Path) -> ValidatedInputs:
    """Stage 1 Gate: verify Layer 1 version lock, fingerprint all inputs, carry over evidence."""
    pinned_ver = _read_pinned_ed_models_version(repo_root)

    schema_env, schema_sha = _load_json_object(repo_root / SCHEMA_CATALOG_REL, SCHEMA_CATALOG_REL)
    empirical_env, empirical_sha = _load_json_object(
        repo_root / EMPIRICAL_PROFILE_REL, EMPIRICAL_PROFILE_REL
    )
    rules, overrides_sha = _load_override_rules(repo_root)

    schema_ver = schema_env.get("upstream_versions", {}).get("ed-models")
    if schema_ver != pinned_ver:
        raise FidelityError(
            f"Version skew: root pyproject.toml pins ed-models=={pinned_ver}, "
            f"but {SCHEMA_CATALOG_REL} was built for ed-models=={schema_ver!r}. "
            "Re-run `uv run ed-schema-catalog build`."
        )

    source_evidence = empirical_env.get("source_evidence")
    if not isinstance(source_evidence, dict) or "corpus_cache" not in source_evidence:
        raise FidelityError(
            f"{EMPIRICAL_PROFILE_REL} is missing required source_evidence.corpus_cache provenance."
        )

    raw_producers = empirical_env.get("upstream_versions", {}).get("telemetry_producer", [])
    producer_versions = tuple(sorted(str(v) for v in raw_producers))

    schema_payload = schema_env.get("payload")
    empirical_payload = empirical_env.get("payload")
    if not isinstance(schema_payload, dict) or not isinstance(empirical_payload, dict):
        raise FidelityError("Layer 1 artifacts must contain object 'payload' fields.")

    input_fingerprints = {
        EMPIRICAL_PROFILE_REL: f"sha256:{empirical_sha}",
        OVERRIDES_REL: f"sha256:{overrides_sha}",
        SCHEMA_CATALOG_REL: f"sha256:{schema_sha}",
    }

    return ValidatedInputs(
        ed_models_version=pinned_ver,
        telemetry_producer_versions=producer_versions,
        input_fingerprints=input_fingerprints,
        source_evidence=dict(source_evidence),
        schema_payload=schema_payload,
        empirical_payload=empirical_payload,
        rules=rules,
    )
