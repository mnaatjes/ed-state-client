"""Stage 3: Classify ed-models classes and build shared-field candidate writer graphs."""

from __future__ import annotations

from ed_schema_catalog.models import (
    ExtractedCatalog,
    ModelInfo,
    PropertyWriterInfo,
    ResolvedCatalog,
)

ENVELOPE_FIELDS: frozenset[str] = frozenset({"timestamp", "event"})
SNAPSHOT_MODEL_NAMES: frozenset[str] = frozenset(
    {
        "Cargo",
        "Market",
        "ModuleInfo",
        "ModulesInfo",
        "NavRoute",
        "Outfitting",
        "Shipyard",
        "ShipLocker",
        "Backpack",
        "FCMaterials",
    }
)


def classify_model(model: ModelInfo) -> str:
    """Assign a canonical domain category to an extracted ed-models dataclass."""
    if model.name == "StatusTelemetry" or "status" in model.module.split("."):
        return "status_telemetry"
    if model.name in SNAPSHOT_MODEL_NAMES:
        return "snapshot_model"
    if "JournalEvent" in model.bases or model.name == "JournalEvent":
        return "journal_event"
    if "events" in model.module.split("."):
        return "journal_event"
    return "domain_submodel"


def resolve_catalog(extracted: ExtractedCatalog) -> ResolvedCatalog:
    """Transform Stage 2 ExtractedCatalog into a classified ResolvedCatalog with writer graphs."""
    categories: dict[str, str] = {}
    writers_map: dict[str, list[PropertyWriterInfo]] = {}

    for model in extracted.models:
        cat = classify_model(model)
        categories[model.name] = cat

        # Exclude abstract base JournalEvent from candidate writers
        if model.name == "JournalEvent":
            continue
        if cat not in {"journal_event", "status_telemetry", "snapshot_model"}:
            continue

        for fld in model.fields:
            if fld.name in ENVELOPE_FIELDS:
                continue
            writers_map.setdefault(fld.name, []).append(
                PropertyWriterInfo(
                    model_name=model.name,
                    category=cat,
                    type_str=fld.type_str,
                    is_nullable=fld.is_nullable,
                    has_default=fld.has_default,
                )
            )

    sorted_writers: dict[str, tuple[PropertyWriterInfo, ...]] = {
        prop: tuple(sorted(items, key=lambda w: w.model_name))
        for prop, items in sorted(writers_map.items())
    }

    summary: dict[str, int] = {
        "domain_submodels": sum(1 for c in categories.values() if c == "domain_submodel"),
        "journal_events": sum(1 for c in categories.values() if c == "journal_event"),
        "shared_properties": sum(1 for ws in sorted_writers.values() if len(ws) > 1),
        "snapshot_models": sum(1 for c in categories.values() if c == "snapshot_model"),
        "status_flags2_bits": len(extracted.status_flags2),
        "status_flags_bits": len(extracted.status_flags),
        "status_telemetry_models": sum(1 for c in categories.values() if c == "status_telemetry"),
        "total_models": len(extracted.models),
        "unique_properties": len(sorted_writers),
    }

    return ResolvedCatalog(
        manifest=extracted.manifest,
        model_categories=dict(sorted(categories.items())),
        models=extracted.models,
        status_flags=extracted.status_flags,
        status_flags2=extracted.status_flags2,
        property_writers=sorted_writers,
        summary=summary,
    )
