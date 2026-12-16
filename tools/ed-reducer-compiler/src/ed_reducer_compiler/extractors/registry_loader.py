"""Stage 2: Pure loader extracting schema models/fields/modules and known reset events."""

from __future__ import annotations

from ed_reducer_compiler.models import (
    ExtractedRegistry,
    ReducerCompileError,
    SchemaModelInfo,
    ValidatedInputs,
)


def load_registry(inputs: ValidatedInputs) -> ExtractedRegistry:
    """Load normalized schema_catalog models and snapshot_hydration_map reset events."""
    raw_models = inputs.schema_payload.get("models")
    if not isinstance(raw_models, dict):
        raise ReducerCompileError("Schema catalog missing 'models' object.")

    models: dict[str, SchemaModelInfo] = {}
    for name, meta in raw_models.items():
        if not isinstance(name, str) or not isinstance(meta, dict):
            continue
        module = str(meta.get("module", ""))
        raw_fields = meta.get("fields", [])
        field_names = frozenset(
            str(f["name"]) for f in raw_fields if isinstance(f, dict) and "name" in f
        )
        models[name] = SchemaModelInfo(name=name, module=module, fields=field_names)

    raw_resets = inputs.hydration_payload.get("lifecycle_resets", {})
    known_resets = (
        frozenset(str(k) for k in raw_resets) if isinstance(raw_resets, dict) else frozenset()
    )

    return ExtractedRegistry(
        inputs=inputs,
        models=models,
        known_reset_events=known_resets,
    )
