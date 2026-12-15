"""Immutable Intermediate Representation (IR) models for Pipeline 1 (SDD 0002)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class CatalogError(RuntimeError):
    """Raised when a Stage 1 version gate, reflection step, or drift check fails."""


@dataclass(frozen=True, slots=True)
class ValidatedInputManifest:
    """Stage 1 output: verified upstream ed-models version pin."""

    ed_models_version: str


@dataclass(frozen=True, slots=True)
class FieldInfo:
    """Normalized metadata for a single dataclass field."""

    name: str
    type_str: str
    is_nullable: bool
    has_default: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "has_default": self.has_default,
            "is_nullable": self.is_nullable,
            "name": self.name,
            "type_str": self.type_str,
        }


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """Normalized metadata for one public dataclass in ed-models."""

    name: str
    module: str
    bases: tuple[str, ...]
    fields: tuple[FieldInfo, ...]

    def to_dict(self, *, category: str) -> dict[str, Any]:
        return {
            "bases": list(self.bases),
            "category": category,
            "fields": [f.to_dict() for f in self.fields],
            "module": self.module,
            "name": self.name,
        }


@dataclass(frozen=True, slots=True)
class FlagBitInfo:
    """Single bit definition from StatusFlags or StatusFlags2."""

    bit_index: int
    name: str
    value: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "bit_index": self.bit_index,
            "name": self.name,
            "value": self.value,
        }


@dataclass(frozen=True, slots=True)
class ExtractedCatalog:
    """Stage 2 immutable IR output from pure static reflection over ed-models."""

    manifest: ValidatedInputManifest
    models: tuple[ModelInfo, ...]
    status_flags: tuple[FlagBitInfo, ...]
    status_flags2: tuple[FlagBitInfo, ...]


@dataclass(frozen=True, slots=True)
class PropertyWriterInfo:
    """Single candidate event/model capable of writing a given state property."""

    model_name: str
    category: str
    type_str: str
    is_nullable: bool
    has_default: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "has_default": self.has_default,
            "is_nullable": self.is_nullable,
            "model_name": self.model_name,
            "type_str": self.type_str,
        }


@dataclass(frozen=True, slots=True)
class ResolvedCatalog:
    """Stage 3 immutable IR output passed to the pure Stage 4 synthesizer."""

    manifest: ValidatedInputManifest
    model_categories: dict[str, str]
    models: tuple[ModelInfo, ...]
    status_flags: tuple[FlagBitInfo, ...]
    status_flags2: tuple[FlagBitInfo, ...]
    property_writers: dict[str, tuple[PropertyWriterInfo, ...]]
    summary: dict[str, int]
