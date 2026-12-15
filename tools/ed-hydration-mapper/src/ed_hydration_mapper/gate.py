"""Stage 1: Input gate, version lock, fingerprinting, and rules parsing (SDD 0006)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

from ed_hydration_mapper.models import (
    HydrationError,
    HydrationRules,
    LifecycleResetSpec,
    SnapshotRuleSpec,
    ValidatedInputs,
)

SCHEMA_CATALOG_REL = "data/derived/ed_schema_catalog/schema_catalog.json"
EMPIRICAL_PROFILE_REL = "data/derived/ed_corpus_miner/empirical_profile.json"
RULES_REL = "tools/ed-hydration-mapper/rules/hydration_rules.toml"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pinned_ed_models_version(repo_root: Path) -> str:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.exists():
        raise HydrationError("Missing root pyproject.toml")
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    ed_models_src = sources.get("ed-models")
    if not isinstance(ed_models_src, dict):
        raise HydrationError("Missing [tool.uv.sources.ed-models] pin in root pyproject.toml")
    rev = ed_models_src.get("rev") or ed_models_src.get("tag")
    if not isinstance(rev, str) or not rev.strip():
        raise HydrationError("Missing rev/tag under [tool.uv.sources.ed-models] in pyproject.toml")
    return rev.strip().lstrip("v")


def _load_json_object(path: Path, rel_label: str) -> tuple[dict[str, Any], str]:
    if not path.exists():
        raise HydrationError(f"Missing required Layer 1 artifact: {rel_label}")
    raw_bytes = path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HydrationError(f"Invalid JSON in {rel_label}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HydrationError(f"{rel_label} root must be a JSON object.")
    return parsed, digest


def _load_hydration_rules(repo_root: Path) -> tuple[HydrationRules, str]:
    rules_path = repo_root / RULES_REL
    if not rules_path.exists():
        raise HydrationError(f"Missing declarative rules file: {RULES_REL}")
    raw_bytes = rules_path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise HydrationError(f"Invalid TOML in {RULES_REL}: {exc}") from exc

    slices_tbl = parsed.get("state_slices", {})
    raw_slices = slices_tbl.get("names", []) if isinstance(slices_tbl, dict) else []
    if (
        not isinstance(raw_slices, list)
        or not raw_slices
        or not all(isinstance(s, str) and s.strip() for s in raw_slices)
    ):
        raise HydrationError(f"Missing or invalid [state_slices].names in {RULES_REL}")
    state_slices = frozenset(raw_slices)

    snaps_tbl = parsed.get("snapshots", {})
    if not isinstance(snaps_tbl, dict) or not snaps_tbl:
        raise HydrationError(f"Missing or empty [snapshots] table in {RULES_REL}")
    snapshots: list[SnapshotRuleSpec] = []
    for model_name, cfg in sorted(snaps_tbl.items()):
        if not isinstance(model_name, str) or not isinstance(cfg, dict):
            raise HydrationError(f"Invalid [snapshots.{model_name}] entry in {RULES_REL}")
        comp_file = cfg.get("companion_file")
        target_slice = cfg.get("target_slice")
        priority = cfg.get("hydration_priority")
        triggers = cfg.get("trigger_events", [])
        if not isinstance(comp_file, str) or not comp_file.strip():
            raise HydrationError(f"Invalid companion_file for snapshot '{model_name}'")
        if not isinstance(target_slice, str) or not target_slice.strip():
            raise HydrationError(f"Invalid target_slice for snapshot '{model_name}'")
        if isinstance(priority, bool) or not isinstance(priority, int) or priority <= 0:
            raise HydrationError(f"Invalid hydration_priority for snapshot '{model_name}'")
        if not isinstance(triggers, list) or not all(isinstance(t, str) for t in triggers):
            raise HydrationError(f"Invalid trigger_events for snapshot '{model_name}'")
        snapshots.append(
            SnapshotRuleSpec(
                model_name=model_name,
                companion_file=comp_file.strip(),
                target_slice=target_slice.strip(),
                hydration_priority=priority,
                trigger_events=tuple(triggers),
            )
        )

    resets_tbl = parsed.get("lifecycle_resets", {})
    if not isinstance(resets_tbl, dict) or not resets_tbl:
        raise HydrationError(f"Missing or empty [lifecycle_resets] table in {RULES_REL}")
    resets: list[LifecycleResetSpec] = []
    for event_name, cfg in sorted(resets_tbl.items()):
        if not isinstance(event_name, str) or not isinstance(cfg, dict):
            raise HydrationError(f"Invalid [lifecycle_resets.{event_name}] entry in {RULES_REL}")
        clears = cfg.get("clears_slices", [])
        rationale = cfg.get("rationale", "")
        if (
            not isinstance(clears, list)
            or not clears
            or not all(isinstance(c, str) for c in clears)
        ):
            raise HydrationError(f"Invalid clears_slices for lifecycle event '{event_name}'")
        if not isinstance(rationale, str):
            raise HydrationError(f"Invalid rationale for lifecycle event '{event_name}'")
        resets.append(
            LifecycleResetSpec(
                event_name=event_name,
                clears_slices=tuple(sorted(set(clears))),
                rationale=rationale.strip(),
            )
        )

    return (
        HydrationRules(
            state_slices=state_slices,
            snapshots=tuple(snapshots),
            lifecycle_resets=tuple(resets),
        ),
        digest,
    )


def validate_inputs(*, repo_root: Path) -> ValidatedInputs:
    """Stage 1 Gate: verify version lock, fingerprint inputs, parse rules, carry evidence."""
    pinned_ver = _read_pinned_ed_models_version(repo_root)

    schema_env, schema_sha = _load_json_object(repo_root / SCHEMA_CATALOG_REL, SCHEMA_CATALOG_REL)
    empirical_env, empirical_sha = _load_json_object(
        repo_root / EMPIRICAL_PROFILE_REL, EMPIRICAL_PROFILE_REL
    )
    rules, rules_sha = _load_hydration_rules(repo_root)

    schema_ver = schema_env.get("upstream_versions", {}).get("ed-models")
    if schema_ver != pinned_ver:
        raise HydrationError(
            f"Version skew: root pyproject.toml pins ed-models=={pinned_ver}, "
            f"but {SCHEMA_CATALOG_REL} was built for ed-models=={schema_ver!r}."
        )

    source_evidence = empirical_env.get("source_evidence")
    if not isinstance(source_evidence, dict) or "corpus_cache" not in source_evidence:
        raise HydrationError(
            f"{EMPIRICAL_PROFILE_REL} is missing required source_evidence.corpus_cache provenance."
        )

    raw_producers = empirical_env.get("upstream_versions", {}).get("telemetry_producer", [])
    producer_versions = tuple(sorted(str(v) for v in raw_producers))

    schema_payload = schema_env.get("payload")
    empirical_payload = empirical_env.get("payload")
    if not isinstance(schema_payload, dict) or not isinstance(empirical_payload, dict):
        raise HydrationError("Layer 1 artifacts must contain object 'payload' fields.")

    input_fingerprints = {
        EMPIRICAL_PROFILE_REL: f"sha256:{empirical_sha}",
        RULES_REL: f"sha256:{rules_sha}",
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
