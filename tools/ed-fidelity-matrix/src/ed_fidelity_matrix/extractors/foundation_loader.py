"""Stage 2: Pure loader normalizing Layer 1 schema_catalog and empirical_profile IRs."""

from __future__ import annotations

from typing import Any

from ed_fidelity_matrix.models import (
    CandidateWriterInput,
    EmpiricalMetric,
    ExtractedFoundation,
    FidelityError,
    ValidatedInputs,
)


def _parse_metrics_map(raw_map: object, label: str) -> dict[str, EmpiricalMetric]:
    if not isinstance(raw_map, dict):
        raise FidelityError(f"Empirical profile missing '{label}' object.")
    metrics: dict[str, EmpiricalMetric] = {}
    for name, entry in sorted(raw_map.items()):
        if not isinstance(name, str) or not isinstance(entry, dict):
            continue
        raw_rates = entry.get("field_presence_rates", {})
        rates = (
            {str(k): float(v) for k, v in raw_rates.items()} if isinstance(raw_rates, dict) else {}
        )
        metrics[name] = EmpiricalMetric(
            count=int(entry.get("count", 0)),
            cadence_per_hour=float(entry.get("cadence_per_hour", 0.0)),
            field_presence_rates=rates,
        )
    return metrics


def load_foundation(inputs: ValidatedInputs) -> ExtractedFoundation:
    """Parse frozen Layer 1 JSON payloads into strongly-typed immutable IRs."""
    raw_writers: Any = inputs.schema_payload.get("property_writers")
    if not isinstance(raw_writers, dict):
        raise FidelityError("Schema catalog missing 'property_writers' object.")

    aliases = inputs.rules.property_aliases
    merged_writers: dict[str, dict[tuple[str, str], CandidateWriterInput]] = {}
    for prop_name, raw_list in sorted(raw_writers.items()):
        if not isinstance(prop_name, str) or not isinstance(raw_list, list):
            continue
        canonical_prop = aliases.get(prop_name, prop_name)
        bucket = merged_writers.setdefault(canonical_prop, {})
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            cand = CandidateWriterInput(
                model_name=str(item["model_name"]),
                category=str(item["category"]),
                type_str=str(item["type_str"]),
                is_nullable=bool(item["is_nullable"]),
                has_default=bool(item["has_default"]),
            )
            bucket.setdefault((cand.model_name, cand.category), cand)

    property_writers: dict[str, tuple[CandidateWriterInput, ...]] = {
        prop: tuple(sorted(bucket.values(), key=lambda c: (c.model_name, c.category)))
        for prop, bucket in sorted(merged_writers.items())
        if bucket
    }

    event_metrics = _parse_metrics_map(inputs.empirical_payload.get("event_stats"), "event_stats")
    snapshot_metrics = _parse_metrics_map(
        inputs.empirical_payload.get("snapshot_stats"), "snapshot_stats"
    )

    return ExtractedFoundation(
        inputs=inputs,
        property_writers=property_writers,
        event_metrics=event_metrics,
        snapshot_metrics=snapshot_metrics,
    )
