"""Stage 3: Referential integrity validation, cold-start ordering, and empirical overlay."""

from __future__ import annotations

from ed_hydration_mapper.models import (
    ExtractedHydration,
    HydrationError,
    ResolvedHydrationMap,
    ResolvedLifecycleReset,
    ResolvedSnapshotMapping,
    UncuratedTrigger,
)


def resolve_hydration_map(extracted: ExtractedHydration) -> ResolvedHydrationMap:
    """Validate snapshot/reset contracts against schema_catalog and overlay empirical triggers."""
    rules = extracted.inputs.rules
    ver = extracted.inputs.ed_models_version

    resolved_snapshots: dict[str, ResolvedSnapshotMapping] = {}
    curated_trigger_pairs: set[tuple[str, str]] = set()
    ordered_specs = sorted(
        rules.snapshots,
        key=lambda s: (s.hydration_priority, s.model_name),
    )

    for spec in ordered_specs:
        if spec.model_name not in extracted.snapshot_models:
            raise HydrationError(
                f"Snapshot '{spec.model_name}' in rules/hydration_rules.toml is not a "
                f"snapshot_model in ed-models=={ver}."
            )
        if spec.target_slice not in rules.state_slices:
            raise HydrationError(
                f"Snapshot '{spec.model_name}' references undeclared target_slice "
                f"'{spec.target_slice}'."
            )
        for trig in spec.trigger_events:
            if trig not in extracted.all_models:
                raise HydrationError(
                    f"Snapshot '{spec.model_name}' references unknown trigger event '{trig}' "
                    f"(not defined in ed-models=={ver})."
                )
            curated_trigger_pairs.add((trig, spec.model_name))

        obs_triggers: dict[str, int] = {}
        for trig in spec.trigger_events:
            cnt = extracted.observed_triggers.get((trig, spec.model_name), 0)
            if cnt > 0:
                obs_triggers[trig] = cnt

        resolved_snapshots[spec.model_name] = ResolvedSnapshotMapping(
            model_name=spec.model_name,
            companion_file=spec.companion_file,
            target_slice=spec.target_slice,
            hydration_priority=spec.hydration_priority,
            trigger_events=spec.trigger_events,
            observed_snapshot_count=extracted.observed_snapshot_counts.get(spec.model_name, 0),
            observed_trigger_counts=dict(sorted(obs_triggers.items())),
        )

    resolved_resets: dict[str, ResolvedLifecycleReset] = {}
    for reset_spec in rules.lifecycle_resets:
        if reset_spec.event_name not in extracted.all_models:
            raise HydrationError(
                f"Lifecycle reset event '{reset_spec.event_name}' does not exist in "
                f"ed-models=={ver}."
            )
        for sl in reset_spec.clears_slices:
            if sl not in rules.state_slices:
                raise HydrationError(
                    f"Lifecycle reset '{reset_spec.event_name}' clears undeclared slice '{sl}'."
                )
        resolved_resets[reset_spec.event_name] = ResolvedLifecycleReset(
            event_name=reset_spec.event_name,
            clears_slices=reset_spec.clears_slices,
            rationale=reset_spec.rationale,
        )

    unmapped_snapshots = tuple(sorted(extracted.snapshot_models - set(resolved_snapshots.keys())))

    uncurated: list[UncuratedTrigger] = []
    for (j_ev, s_ev), cnt in sorted(
        extracted.observed_triggers.items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    ):
        if (j_ev, s_ev) not in curated_trigger_pairs and s_ev not in resolved_resets:
            uncurated.append(
                UncuratedTrigger(
                    journal_event=j_ev,
                    snapshot_event=s_ev,
                    observed_count=cnt,
                )
            )

    cold_start_order = tuple(s.model_name for s in ordered_specs)
    summary = {
        "curated_snapshots": len(resolved_snapshots),
        "declared_state_slices": len(rules.state_slices),
        "lifecycle_reset_events": len(resolved_resets),
        "observed_snapshots": sum(
            1 for s in resolved_snapshots.values() if s.observed_snapshot_count > 0
        ),
        "uncurated_empirical_triggers": len(uncurated),
        "unmapped_schema_snapshots": len(unmapped_snapshots),
    }

    return ResolvedHydrationMap(
        inputs=extracted.inputs,
        cold_start_order=cold_start_order,
        snapshots=dict(sorted(resolved_snapshots.items())),
        lifecycle_resets=dict(sorted(resolved_resets.items())),
        state_slices=tuple(sorted(rules.state_slices)),
        unmapped_schema_snapshots=unmapped_snapshots,
        uncurated_empirical_triggers=tuple(uncurated),
        summary=summary,
    )
