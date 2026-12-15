"""Stage 3: Deterministic composite fidelity scoring & override validation (ADR 0005)."""

from __future__ import annotations

import math

from ed_fidelity_matrix.models import (
    CandidateWriterInput,
    EmpiricalMetric,
    ExtractedFoundation,
    FidelityError,
    PropertyRanking,
    ResolvedMatrix,
    ScoredWriter,
)

WEIGHT_SCHEMA = 0.30
WEIGHT_AUTHORITY = 0.25
WEIGHT_PRESENCE = 0.25
WEIGHT_CADENCE = 0.20

UNOBSERVED_PRESENCE_PRIOR = 0.50
CADENCE_SATURATION_PER_HOUR = 60.0
UNMAPPED_STATE_PATH = "*unmapped*"

AUTHORITY_SCORES: dict[str, float] = {
    "status_telemetry": 1.0,
    "snapshot_model": 0.85,
    "journal_event": 0.70,
}

# Known naming aliases between ed-models class names and raw Elite Dangerous JSON event names
SNAPSHOT_NAME_ALIASES: dict[str, str] = {
    "ModulesInfo": "ModuleInfo",
}


def _lookup_empirical_metric(
    writer: CandidateWriterInput,
    foundation: ExtractedFoundation,
) -> EmpiricalMetric | None:
    if writer.category == "status_telemetry":
        return foundation.event_metrics.get("Status")
    if writer.category == "snapshot_model":
        if writer.model_name == "Status":
            return foundation.event_metrics.get("Status")
        alias = SNAPSHOT_NAME_ALIASES.get(writer.model_name, writer.model_name)
        return foundation.snapshot_metrics.get(alias)
    return foundation.event_metrics.get(writer.model_name)


# StatusTelemetry fields nested inside parent dicts in raw Status.json
STATUS_NESTED_PARENT_KEYS: dict[str, str] = {
    "FuelMain": "Fuel",
    "FuelReservoir": "Fuel",
}


def _lookup_field_presence_rate(
    prop_name: str,
    writer_category: str,
    rates: dict[str, float],
) -> float:
    if prop_name in rates:
        return rates[prop_name]
    normalized = prop_name.replace("_", "").lower()
    for key, val in rates.items():
        if key.replace("_", "").lower() == normalized:
            return val
    if writer_category == "status_telemetry":
        parent_key = STATUS_NESTED_PARENT_KEYS.get(prop_name)
        if parent_key is not None and parent_key in rates:
            return rates[parent_key]
    return 0.0


def _score_candidate(
    prop_name: str,
    writer: CandidateWriterInput,
    metric: EmpiricalMetric | None,
) -> ScoredWriter:
    if not writer.is_nullable and not writer.has_default:
        s_schema = 1.0
    elif not writer.is_nullable:
        s_schema = 0.70
    else:
        s_schema = 0.35

    s_authority = AUTHORITY_SCORES.get(writer.category, 0.50)

    if metric is not None and metric.count > 0:
        observed = True
        observed_count = metric.count
        cadence = metric.cadence_per_hour
        rate = _lookup_field_presence_rate(prop_name, writer.category, metric.field_presence_rates)
        presence_rate: float | None = rate
        s_presence = rate
        effective_cadence = max(0.0, cadence) * s_presence
        s_cadence = round(
            min(
                1.0,
                math.log1p(effective_cadence) / math.log1p(CADENCE_SATURATION_PER_HOUR),
            ),
            6,
        )
    else:
        observed = False
        observed_count = 0
        cadence = 0.0
        presence_rate = None
        s_presence = UNOBSERVED_PRESENCE_PRIOR
        s_cadence = 0.0

    composite = round(
        WEIGHT_SCHEMA * s_schema
        + WEIGHT_AUTHORITY * s_authority
        + WEIGHT_PRESENCE * s_presence
        + WEIGHT_CADENCE * s_cadence,
        6,
    )

    return ScoredWriter(
        model_name=writer.model_name,
        category=writer.category,
        type_str=writer.type_str,
        is_nullable=writer.is_nullable,
        has_default=writer.has_default,
        empirical_observed=observed,
        observed_count=observed_count,
        cadence_per_hour=cadence,
        field_presence_rate=presence_rate,
        score_schema=s_schema,
        score_authority=s_authority,
        score_presence=round(s_presence, 6),
        score_cadence=s_cadence,
        composite_score=composite,
    )


def resolve_fidelity_matrix(foundation: ExtractedFoundation) -> ResolvedMatrix:
    """Score and rank all domain properties into primary vs. fallback writers."""
    rules = foundation.inputs.rules

    # Fail-fast validation of [primary_overrides]
    for override_prop, target_model in sorted(rules.primary_overrides.items()):
        if override_prop in rules.ignored_properties:
            raise FidelityError(
                f"Override conflict: property '{override_prop}' is listed in both "
                "[ignored_properties] and [primary_overrides]."
            )
        candidates = foundation.property_writers.get(override_prop)
        if not candidates:
            raise FidelityError(
                f"Invalid [primary_overrides] entry: property '{override_prop}' "
                "does not exist in schema_catalog.json."
            )
        valid_models = {c.model_name for c in candidates}
        if target_model not in valid_models:
            raise FidelityError(
                f"Invalid [primary_overrides] entry: model '{target_model}' is not a "
                f"schema candidate writer for '{override_prop}' "
                f"(valid: {sorted(valid_models)})."
            )

    rankings: dict[str, PropertyRanking] = {}
    ignored_present: list[str] = []

    for prop_name, candidates in sorted(foundation.property_writers.items()):
        if prop_name in rules.ignored_properties:
            ignored_present.append(prop_name)
            continue

        scored = [
            _score_candidate(prop_name, c, _lookup_empirical_metric(c, foundation))
            for c in candidates
        ]
        scored.sort(
            key=lambda w: (
                -w.composite_score,
                not w.empirical_observed,
                w.model_name,
            )
        )

        override_model = rules.primary_overrides.get(prop_name)
        override_applied = False
        if override_model is not None:
            idx = next(i for i, w in enumerate(scored) if w.model_name == override_model)
            chosen = scored.pop(idx)
            scored.insert(0, chosen)
            override_applied = True

        primary = scored[0]
        fallbacks = tuple(scored[1:])
        observed_count = sum(1 for w in scored if w.empirical_observed)
        state_path = rules.mapped_state_paths.get(prop_name, UNMAPPED_STATE_PATH)

        rankings[prop_name] = PropertyRanking(
            property_name=prop_name,
            state_path=state_path,
            primary=primary,
            fallbacks=fallbacks,
            candidate_count=len(scored),
            observed_writer_count=observed_count,
            override_applied=override_applied,
        )

    multi_writer = sum(1 for r in rankings.values() if r.candidate_count > 1)
    empirically_backed = sum(1 for r in rankings.values() if r.observed_writer_count > 0)
    unobserved_only = sum(1 for r in rankings.values() if r.observed_writer_count == 0)
    mapped_count = sum(1 for r in rankings.values() if r.state_path != UNMAPPED_STATE_PATH)
    unmapped_count = len(rankings) - mapped_count
    override_count = sum(1 for r in rankings.values() if r.override_applied)

    summary = {
        "empirically_backed_properties": empirically_backed,
        "ignored_properties": len(ignored_present),
        "mapped_properties": mapped_count,
        "multi_writer_properties": multi_writer,
        "overrides_applied": override_count,
        "single_writer_properties": len(rankings) - multi_writer,
        "total_ranked_properties": len(rankings),
        "unmapped_properties": unmapped_count,
        "unobserved_only_properties": unobserved_only,
    }

    return ResolvedMatrix(
        inputs=foundation.inputs,
        rankings=rankings,
        ignored_properties=tuple(sorted(ignored_present)),
        summary=summary,
    )
