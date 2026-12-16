"""Stage 3: Enforce INV-RED-01 & INV-RED-05 and resolve merged event branches."""

from __future__ import annotations

from typing import Any

from ed_reducer_compiler.models import (
    CompiledSuite,
    ExtractedRegistry,
    ReducerCompileError,
    ResolvedEventBranch,
    ResolvedReducer,
)


def resolve_reducers(extracted: ExtractedRegistry) -> CompiledSuite:
    """Validate every YAML reducer spec against schema_catalog and merge event branches."""
    models = extracted.models
    ver = extracted.inputs.ed_models_version
    resolved_reducers: list[ResolvedReducer] = []

    seen_slices: set[str] = set()
    seen_modules: set[str] = set()

    for spec in extracted.inputs.specs:
        if spec.slice_name in seen_slices:
            raise ReducerCompileError(f"Duplicate slice_name '{spec.slice_name}' across specs.")
        if spec.module_name in seen_modules:
            raise ReducerCompileError(f"Duplicate module_name '{spec.module_name}' across specs.")
        seen_slices.add(spec.slice_name)
        seen_modules.add(spec.module_name)

        target_fields = {f.name: f for f in spec.fields}
        if len(target_fields) != len(spec.fields):
            raise ReducerCompileError(
                f"{spec.source_rel_path}: duplicate field name declared in fields."
            )

        # Merge handlers + resets per event class while preserving deterministic order
        branch_order: list[str] = []
        branch_field_maps: dict[str, dict[str, str]] = {}
        branch_clears: dict[str, list[str]] = {}
        branch_literals: dict[str, dict[str, Any]] = {}

        for handler in spec.handlers:
            if handler.event not in models:
                raise ReducerCompileError(
                    f"INV-RED-01 violation in {spec.source_rel_path}: handler event "
                    f"'{handler.event}' does not exist in ed-models=={ver}."
                )
            if handler.event not in branch_field_maps:
                branch_order.append(handler.event)
                branch_field_maps[handler.event] = {}
                branch_clears[handler.event] = []
                branch_literals[handler.event] = {}
            schema_model = models[handler.event]
            for src_field, dst_field in handler.field_map.items():
                if src_field not in schema_model.fields:
                    raise ReducerCompileError(
                        f"INV-RED-01 violation in {spec.source_rel_path}: source field "
                        f"'{src_field}' does not exist on '{handler.event}' in ed-models=={ver}."
                    )
                if dst_field not in target_fields:
                    raise ReducerCompileError(
                        f"INV-RED-05 violation in {spec.source_rel_path}: target field "
                        f"'{dst_field}' is not declared on slice '{spec.slice_name}'."
                    )
                branch_field_maps[handler.event][src_field] = dst_field

            for dst_field, lit_val in handler.set_literals.items():
                if dst_field not in target_fields:
                    raise ReducerCompileError(
                        f"INV-RED-05 violation in {spec.source_rel_path}: set_literals target "
                        f"'{dst_field}' is not declared on slice '{spec.slice_name}'."
                    )
                branch_literals[handler.event][dst_field] = lit_val

        for reset in spec.resets:
            if reset.event not in models:
                raise ReducerCompileError(
                    f"INV-RED-01 violation in {spec.source_rel_path}: reset event "
                    f"'{reset.event}' does not exist in ed-models=={ver}."
                )
            if reset.event not in branch_field_maps:
                branch_order.append(reset.event)
                branch_field_maps[reset.event] = {}
                branch_clears[reset.event] = []
                branch_literals[reset.event] = {}
            for dst_field in reset.clear_fields:
                if dst_field not in target_fields:
                    raise ReducerCompileError(
                        f"INV-RED-05 violation in {spec.source_rel_path}: reset '{reset.event}' "
                        f"clears undeclared field '{dst_field}' on '{spec.slice_name}'."
                    )
                if dst_field not in branch_clears[reset.event]:
                    branch_clears[reset.event].append(dst_field)

            for dst_field, lit_val in reset.set_literals.items():
                if dst_field not in target_fields:
                    raise ReducerCompileError(
                        f"INV-RED-05 violation in {spec.source_rel_path}: reset '{reset.event}' "
                        f"set_literals target '{dst_field}' is not declared on '{spec.slice_name}'."
                    )
                branch_literals[reset.event][dst_field] = lit_val

        branches: list[ResolvedEventBranch] = []
        for ev_name in branch_order:
            branches.append(
                ResolvedEventBranch(
                    event_name=ev_name,
                    event_module=models[ev_name].module,
                    field_map=dict(sorted(branch_field_maps[ev_name].items())),
                    clear_fields=tuple(branch_clears[ev_name]),
                    set_literals=dict(sorted(branch_literals[ev_name].items())),
                )
            )

        resolved_reducers.append(
            ResolvedReducer(
                slice_name=spec.slice_name,
                module_name=spec.module_name,
                reducer_name=spec.reducer_name,
                description=spec.description,
                source_rel_path=spec.source_rel_path,
                fields=spec.fields,
                branches=tuple(branches),
                custom_hook=spec.custom_hook,
            )
        )

    total_fields = sum(len(r.fields) for r in resolved_reducers)
    total_branches = sum(len(r.branches) for r in resolved_reducers)

    summary = {
        "compiled_reducers": len(resolved_reducers),
        "total_event_branches": total_branches,
        "total_slice_fields": total_fields,
    }

    return CompiledSuite(
        inputs=extracted.inputs,
        reducers=tuple(resolved_reducers),
        summary=summary,
    )
