"""Immutable intermediate representations (IRs) for Layer 3 ed-reducer-compiler (SDD 0007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class ReducerCompileError(RuntimeError):
    """Raised when Stage 1–4 validation, invariant checks, or compilation fails."""


@dataclass(frozen=True)
class FieldSpec:
    """One typed field on a compiled State Slice dataclass."""

    name: str
    type_str: str
    default: Any


@dataclass(frozen=True)
class HandlerSpec:
    """One allowlisted event handler branch inside a reducer spec."""

    event: str
    role: str
    field_map: dict[str, str]
    set_literals: dict[str, Any]


@dataclass(frozen=True)
class ResetSpec:
    """One lifecycle reset branch clearing specified fields back to defaults."""

    event: str
    clear_fields: tuple[str, ...]
    set_literals: dict[str, Any]


@dataclass(frozen=True)
class ReducerSpec:
    """Parsed declarative YAML reducer specification from rules/reducers/<module>.yaml."""

    slice_name: str
    module_name: str
    reducer_name: str
    description: str
    fields: tuple[FieldSpec, ...]
    handlers: tuple[HandlerSpec, ...]
    resets: tuple[ResetSpec, ...]
    source_rel_path: str
    custom_hook: str | None = None


@dataclass(frozen=True)
class ValidatedInputs:
    """Stage 1 output: verified version lock, fingerprints, evidence, and parsed specs."""

    ed_models_version: str
    telemetry_producer_versions: tuple[str, ...]
    input_fingerprints: dict[str, str]
    source_evidence: dict[str, Any]
    schema_payload: dict[str, Any]
    hydration_payload: dict[str, Any]
    specs: tuple[ReducerSpec, ...]


@dataclass(frozen=True)
class SchemaModelInfo:
    """Normalized model metadata extracted from schema_catalog.json."""

    name: str
    module: str
    fields: frozenset[str]


@dataclass(frozen=True)
class ExtractedRegistry:
    """Stage 2 output: schema model lookup map + known hydration resets + specs."""

    inputs: ValidatedInputs
    models: dict[str, SchemaModelInfo]
    known_reset_events: frozenset[str]


@dataclass(frozen=True)
class ResolvedEventBranch:
    """Merged deterministic branch for a single ed-models event class."""

    event_name: str
    event_module: str
    field_map: dict[str, str]
    clear_fields: tuple[str, ...]
    set_literals: dict[str, Any]


@dataclass(frozen=True)
class ResolvedReducer:
    """Validated reducer ready for pure Stage 4 Python code synthesis."""

    slice_name: str
    module_name: str
    reducer_name: str
    description: str
    source_rel_path: str
    fields: tuple[FieldSpec, ...]
    branches: tuple[ResolvedEventBranch, ...]
    custom_hook: str | None = None

    def to_manifest_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "fields": [f.name for f in self.fields],
            "handled_events": [b.event_name for b in self.branches],
            "module_name": self.module_name,
            "output_path": f"src/ed_state_client/_generated/reducers/{self.module_name}.py",
            "reducer_name": self.reducer_name,
            "slice_name": self.slice_name,
            "source_spec": self.source_rel_path,
        }


@dataclass(frozen=True)
class CompiledSuite:
    """Stage 3 output: all validated reducers ready for Stage 4 emission."""

    inputs: ValidatedInputs
    reducers: tuple[ResolvedReducer, ...]
    summary: dict[str, int]
