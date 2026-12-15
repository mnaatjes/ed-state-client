"""Stage 2: Pure loader extracting schema model sets and empirical snapshot observations."""

from __future__ import annotations

from ed_hydration_mapper.models import ExtractedHydration, HydrationError, ValidatedInputs


def load_hydration_inputs(inputs: ValidatedInputs) -> ExtractedHydration:
    """Extract schema models, snapshot models, and empirical snapshot/trigger counts."""
    raw_models = inputs.schema_payload.get("models")
    if not isinstance(raw_models, dict):
        raise HydrationError("Schema catalog missing 'models' object.")

    all_models: set[str] = set()
    snapshot_models: set[str] = set()
    for name, meta in raw_models.items():
        if not isinstance(name, str) or not isinstance(meta, dict):
            continue
        all_models.add(name)
        if meta.get("category") == "snapshot_model":
            snapshot_models.add(name)

    observed_snapshot_counts: dict[str, int] = {}
    raw_snap_stats = inputs.empirical_payload.get("snapshot_stats", {})
    if isinstance(raw_snap_stats, dict):
        for sname, sdata in raw_snap_stats.items():
            if isinstance(sname, str) and isinstance(sdata, dict):
                observed_snapshot_counts[sname] = int(sdata.get("count", 0))

    raw_event_stats = inputs.empirical_payload.get("event_stats", {})
    if isinstance(raw_event_stats, dict) and isinstance(raw_event_stats.get("Status"), dict):
        observed_snapshot_counts["Status"] = int(raw_event_stats["Status"].get("count", 0))

    observed_triggers: dict[tuple[str, str], int] = {}
    raw_triggers = inputs.empirical_payload.get("snapshot_triggers", {})
    if isinstance(raw_triggers, dict):
        for pair_key, cnt in raw_triggers.items():
            parts = str(pair_key).split(" -> ")
            if len(parts) == 2:
                observed_triggers[(parts[0].strip(), parts[1].strip())] = int(cnt)

    return ExtractedHydration(
        inputs=inputs,
        all_models=frozenset(all_models),
        snapshot_models=frozenset(snapshot_models),
        observed_snapshot_counts=observed_snapshot_counts,
        observed_triggers=observed_triggers,
    )
