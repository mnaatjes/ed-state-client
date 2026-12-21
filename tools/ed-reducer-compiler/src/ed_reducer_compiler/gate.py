"""Stage 1: Input gate, version lock, YAML registry parsing, and fingerprinting (SDD 0007)."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

import yaml

from ed_reducer_compiler.models import (
    FieldSpec,
    HandlerSpec,
    ReducerCompileError,
    ReducerSpec,
    ResetSpec,
    ValidatedInputs,
)

SCHEMA_CATALOG_REL = "data/derived/ed_schema_catalog/schema_catalog.json"
HYDRATION_MAP_REL = "data/derived/ed_hydration_mapper/snapshot_hydration_map.json"
REDUCERS_DIR_REL = "tools/ed-reducer-compiler/rules/reducers"
VALID_ROLES: frozenset[str] = frozenset({"startup", "transition", "snapshot"})
ALLOWED_TOP_KEYS: frozenset[str] = frozenset(
    {"slice_name", "module_name", "reducer_name", "description", "fields", "handlers", "resets"}
)
ALLOWED_FIELD_KEYS: frozenset[str] = frozenset({"name", "type", "default"})
ALLOWED_HANDLER_KEYS: frozenset[str] = frozenset({"event", "role", "field_map", "set_literals"})
ALLOWED_RESET_KEYS: frozenset[str] = frozenset({"event", "clear_fields", "set_literals"})


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pinned_ed_models_version(repo_root: Path) -> str:
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.exists():
        raise ReducerCompileError("Missing root pyproject.toml")
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    ed_models_src = sources.get("ed-models")
    if not isinstance(ed_models_src, dict):
        raise ReducerCompileError("Missing [tool.uv.sources.ed-models] pin in root pyproject.toml")
    rev = ed_models_src.get("rev") or ed_models_src.get("tag")
    if not isinstance(rev, str) or not rev.strip():
        raise ReducerCompileError(
            "Missing rev/tag under [tool.uv.sources.ed-models] in pyproject.toml"
        )
    return rev.strip().lstrip("v")


def _load_json_object(path: Path, rel_label: str) -> tuple[dict[str, Any], str]:
    if not path.exists():
        raise ReducerCompileError(f"Missing required derived artifact: {rel_label}")
    raw_bytes = path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise ReducerCompileError(f"Invalid JSON in {rel_label}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ReducerCompileError(f"{rel_label} root must be a JSON object.")
    return parsed, digest


def _parse_single_yaml_spec(yaml_path: Path, rel_path: str) -> tuple[ReducerSpec, str]:
    raw_bytes = yaml_path.read_bytes()
    digest = _sha256_bytes(raw_bytes)
    try:
        parsed = yaml.safe_load(raw_bytes.decode("utf-8"))
    except yaml.YAMLError as exc:
        raise ReducerCompileError(f"Invalid YAML in {rel_path}: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ReducerCompileError(f"{rel_path} root must be a YAML mapping.")
    unknown_top = set(parsed.keys()) - ALLOWED_TOP_KEYS
    if unknown_top:
        raise ReducerCompileError(f"{rel_path}: unknown top-level key(s): {sorted(unknown_top)}")

    slice_name = parsed.get("slice_name")
    module_name = parsed.get("module_name")
    reducer_name = parsed.get("reducer_name")
    description = parsed.get("description", "")

    if not isinstance(slice_name, str) or not slice_name.isidentifier():
        raise ReducerCompileError(f"{rel_path}: invalid slice_name={slice_name!r}")
    if not isinstance(module_name, str) or not module_name.isidentifier():
        raise ReducerCompileError(f"{rel_path}: invalid module_name={module_name!r}")
    if module_name != yaml_path.stem:
        raise ReducerCompileError(
            f"INV-RED-05 violation in {rel_path}: module_name={module_name!r} "
            f"must match filename stem {yaml_path.stem!r}."
        )
    if not isinstance(reducer_name, str) or not reducer_name.isidentifier():
        raise ReducerCompileError(f"{rel_path}: invalid reducer_name={reducer_name!r}")
    if not isinstance(description, str):
        raise ReducerCompileError(f"{rel_path}: description must be a string.")

    raw_fields = parsed.get("fields")
    if not isinstance(raw_fields, list) or not raw_fields:
        raise ReducerCompileError(f"{rel_path}: must declare at least 1 field.")
    fields: list[FieldSpec] = []
    for item in raw_fields:
        if not isinstance(item, dict):
            raise ReducerCompileError(f"{rel_path}: each field entry must be a mapping.")
        unknown_f = set(item.keys()) - ALLOWED_FIELD_KEYS
        if unknown_f:
            raise ReducerCompileError(f"{rel_path}: unknown field key(s): {sorted(unknown_f)}")
        fname = item.get("name")
        ftype = item.get("type")
        if not isinstance(fname, str) or not fname.isidentifier():
            raise ReducerCompileError(f"{rel_path}: invalid field name={fname!r}")
        if not isinstance(ftype, str) or not ftype.strip():
            raise ReducerCompileError(f"{rel_path}: invalid type for field '{fname}'")
        fields.append(FieldSpec(name=fname, type_str=ftype.strip(), default=item.get("default")))

    raw_handlers = parsed.get("handlers")
    if not isinstance(raw_handlers, list) or not raw_handlers:
        raise ReducerCompileError(f"{rel_path}: must declare at least 1 handler.")
    handlers: list[HandlerSpec] = []
    for h in raw_handlers:
        if not isinstance(h, dict):
            raise ReducerCompileError(f"{rel_path}: each handler entry must be a mapping.")
        unknown_h = set(h.keys()) - ALLOWED_HANDLER_KEYS
        if unknown_h:
            raise ReducerCompileError(f"{rel_path}: unknown handler key(s): {sorted(unknown_h)}")
        ev = h.get("event")
        role = h.get("role", "transition")
        fmap = h.get("field_map", {})
        lits = h.get("set_literals", {})
        if not isinstance(ev, str) or not ev.isidentifier():
            raise ReducerCompileError(f"{rel_path}: invalid handler event={ev!r}")
        if not isinstance(role, str) or role not in VALID_ROLES:
            raise ReducerCompileError(
                f"{rel_path}: handler '{ev}' has invalid role={role!r} "
                f"(expected one of {sorted(VALID_ROLES)})."
            )
        if not isinstance(fmap, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in fmap.items()
        ):
            raise ReducerCompileError(f"{rel_path}: invalid field_map on handler '{ev}'")
        if not isinstance(lits, dict) or not all(isinstance(k, str) for k in lits):
            raise ReducerCompileError(f"{rel_path}: invalid set_literals on handler '{ev}'")
        handlers.append(
            HandlerSpec(
                event=ev,
                role=role,
                field_map=dict(fmap),
                set_literals=dict(lits),
            )
        )

    raw_resets = parsed.get("resets", [])
    if not isinstance(raw_resets, list):
        raise ReducerCompileError(f"{rel_path}: resets must be a list.")
    resets: list[ResetSpec] = []
    for r in raw_resets:
        if not isinstance(r, dict):
            raise ReducerCompileError(f"{rel_path}: each reset entry must be a mapping.")
        unknown_r = set(r.keys()) - ALLOWED_RESET_KEYS
        if unknown_r:
            raise ReducerCompileError(f"{rel_path}: unknown reset key(s): {sorted(unknown_r)}")
        ev = r.get("event")
        clears = r.get("clear_fields", [])
        lits = r.get("set_literals", {})
        if not isinstance(ev, str) or not ev.isidentifier():
            raise ReducerCompileError(f"{rel_path}: invalid reset event={ev!r}")
        if not isinstance(clears, list) or not all(isinstance(c, str) for c in clears):
            raise ReducerCompileError(f"{rel_path}: invalid clear_fields on reset '{ev}'")
        if not isinstance(lits, dict) or not all(isinstance(k, str) for k in lits):
            raise ReducerCompileError(f"{rel_path}: invalid set_literals on reset '{ev}'")
        resets.append(
            ResetSpec(
                event=ev,
                clear_fields=tuple(clears),
                set_literals=dict(lits),
            )
        )

    return (
        ReducerSpec(
            slice_name=slice_name,
            module_name=module_name,
            reducer_name=reducer_name,
            description=description.strip(),
            fields=tuple(fields),
            handlers=tuple(handlers),
            resets=tuple(resets),
            source_rel_path=rel_path,
        ),
        digest,
    )


def validate_inputs(*, repo_root: Path) -> ValidatedInputs:
    """Stage 1 Gate: verify version lock, parse YAML registry, fingerprint all inputs."""
    pinned_ver = _read_pinned_ed_models_version(repo_root)

    schema_env, schema_sha = _load_json_object(repo_root / SCHEMA_CATALOG_REL, SCHEMA_CATALOG_REL)
    hydration_env, hydration_sha = _load_json_object(
        repo_root / HYDRATION_MAP_REL, HYDRATION_MAP_REL
    )

    schema_ver = schema_env.get("upstream_versions", {}).get("ed-models")
    if schema_ver != pinned_ver:
        raise ReducerCompileError(
            f"Version skew: root pyproject.toml pins ed-models=={pinned_ver}, "
            f"but {SCHEMA_CATALOG_REL} was built for ed-models=={schema_ver!r}."
        )
    hydration_ver = hydration_env.get("upstream_versions", {}).get("ed-models")
    if hydration_ver != pinned_ver:
        raise ReducerCompileError(
            f"Version skew: root pyproject.toml pins ed-models=={pinned_ver}, "
            f"but {HYDRATION_MAP_REL} was built for ed-models=={hydration_ver!r}."
        )

    reducers_dir = repo_root / REDUCERS_DIR_REL
    if not reducers_dir.is_dir():
        raise ReducerCompileError(f"Missing YAML reducer registry directory: {REDUCERS_DIR_REL}")

    input_fingerprints: dict[str, str] = {
        HYDRATION_MAP_REL: f"sha256:{hydration_sha}",
        SCHEMA_CATALOG_REL: f"sha256:{schema_sha}",
    }

    specs: list[ReducerSpec] = []
    for entry in sorted(reducers_dir.iterdir()):
        if entry.name.startswith("."):
            continue
        if not entry.is_file() or entry.suffix != ".yaml":
            raise ReducerCompileError(
                f"INV-RED-05 violation: unexpected entry in {REDUCERS_DIR_REL}/: {entry.name} "
                "(only *.yaml reducer specs allowed)."
            )
        rel = entry.relative_to(repo_root).as_posix()
        spec, digest = _parse_single_yaml_spec(entry, rel)
        specs.append(spec)
        input_fingerprints[rel] = f"sha256:{digest}"

    if not specs:
        raise ReducerCompileError(f"No *.yaml reducer specs found in {REDUCERS_DIR_REL}/")

    source_evidence = hydration_env.get("source_evidence", {})
    if not isinstance(source_evidence, dict):
        source_evidence = {}

    raw_producers = hydration_env.get("upstream_versions", {}).get("telemetry_producer", [])
    producer_versions = tuple(sorted(str(v) for v in raw_producers))

    schema_payload = schema_env.get("payload")
    hydration_payload = hydration_env.get("payload")
    if not isinstance(schema_payload, dict) or not isinstance(hydration_payload, dict):
        raise ReducerCompileError("Derived JSON artifacts must contain object 'payload' fields.")

    return ValidatedInputs(
        ed_models_version=pinned_ver,
        telemetry_producer_versions=producer_versions,
        input_fingerprints=dict(sorted(input_fingerprints.items())),
        source_evidence=dict(source_evidence),
        schema_payload=schema_payload,
        hydration_payload=hydration_payload,
        specs=tuple(specs),
    )
