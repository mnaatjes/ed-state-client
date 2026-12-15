"""Stage 2: Pure read-only static reflection over ed-models dataclasses and IntFlag enums."""

from __future__ import annotations

import dataclasses
import enum
import importlib
import inspect
import pkgutil
import types
import typing
from typing import Any

import ed_models

from ed_schema_catalog.models import (
    ExtractedCatalog,
    FieldInfo,
    FlagBitInfo,
    ModelInfo,
    ValidatedInputManifest,
)


def _format_type_annotation(tp: Any) -> tuple[str, bool]:
    """Normalize a Python type annotation to a canonical string and nullability flag."""
    if tp is type(None):
        return "None", True

    if isinstance(tp, str):
        cleaned = tp.strip()
        is_nullable = "None" in cleaned or cleaned.startswith("Optional[")
        return cleaned, is_nullable

    origin = typing.get_origin(tp)
    args = typing.get_args(tp)

    if origin is types.UnionType or origin is typing.Union:
        parts = [_format_type_annotation(a) for a in args]
        is_nullable = any(flag for _, flag in parts)
        non_none = sorted({name for name, _ in parts if name != "None"})
        if is_nullable:
            return " | ".join([*non_none, "None"]), True
        return " | ".join(non_none), False

    if origin is not None:
        origin_name = getattr(origin, "__name__", str(origin)).replace("typing.", "")
        if args:
            rendered_args = ", ".join(_format_type_annotation(a)[0] for a in args)
            return f"{origin_name}[{rendered_args}]", False
        return origin_name, False

    if isinstance(tp, type):
        return tp.__name__, False

    text = str(tp).replace("typing.", "")
    return text, ("None" in text or "Optional[" in text)


def _extract_model_fields(cls: type[Any]) -> tuple[FieldInfo, ...]:
    try:
        resolved_hints = typing.get_type_hints(cls)
    except Exception:
        resolved_hints = {}

    extracted: list[FieldInfo] = []
    for fld in dataclasses.fields(cls):
        raw_tp = resolved_hints.get(fld.name, fld.type)
        type_str, is_nullable = _format_type_annotation(raw_tp)
        has_default = (
            fld.default is not dataclasses.MISSING or fld.default_factory is not dataclasses.MISSING
        )
        extracted.append(
            FieldInfo(
                name=fld.name,
                type_str=type_str,
                is_nullable=is_nullable,
                has_default=has_default,
            )
        )
    return tuple(extracted)


def _extract_flag_bits(flag_enum: type[enum.IntFlag]) -> tuple[FlagBitInfo, ...]:
    bits: list[FlagBitInfo] = []
    for member in flag_enum:
        val = int(member.value)
        if val <= 0 or (val & (val - 1)) != 0:
            continue
        bits.append(
            FlagBitInfo(
                bit_index=val.bit_length() - 1,
                name=str(member.name),
                value=val,
            )
        )
    bits.sort(key=lambda b: b.bit_index)
    return tuple(bits)


def inspect_ed_models(manifest: ValidatedInputManifest) -> ExtractedCatalog:
    """Inspect all public dataclasses and StatusFlags enums across all ed_models submodules."""
    discovered: dict[str, ModelInfo] = {}

    modules: list[types.ModuleType] = [ed_models]
    for mod_info in pkgutil.walk_packages(ed_models.__path__, prefix="ed_models."):
        modules.append(importlib.import_module(mod_info.name))

    for mod in modules:
        for attr_name, obj in inspect.getmembers(mod, inspect.isclass):
            if attr_name.startswith("_"):
                continue
            if not dataclasses.is_dataclass(obj):
                continue
            if not getattr(obj, "__module__", "").startswith("ed_models"):
                continue
            if obj.__name__ in discovered:
                continue

            bases = tuple(
                base.__name__
                for base in obj.__bases__
                if base is not object and not base.__name__.startswith("_")
            )
            discovered[obj.__name__] = ModelInfo(
                name=obj.__name__,
                module=obj.__module__,
                bases=bases,
                fields=_extract_model_fields(obj),
            )

    status_flags = _extract_flag_bits(ed_models.StatusFlags)
    status_flags2 = _extract_flag_bits(ed_models.StatusFlags2)

    return ExtractedCatalog(
        manifest=manifest,
        models=tuple(discovered[k] for k in sorted(discovered.keys())),
        status_flags=status_flags,
        status_flags2=status_flags2,
    )
