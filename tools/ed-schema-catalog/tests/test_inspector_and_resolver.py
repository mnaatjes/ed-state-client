"""Unit tests for Stage 2 static reflection and Stage 3 catalog resolver."""

from __future__ import annotations

from ed_schema_catalog.extractors.schema_inspector import inspect_ed_models
from ed_schema_catalog.models import ValidatedInputManifest
from ed_schema_catalog.resolvers.catalog_resolver import resolve_catalog


def test_inspector_and_resolver_extract_models_flags_and_writers() -> None:
    manifest = ValidatedInputManifest(ed_models_version="0.2.1")
    extracted = inspect_ed_models(manifest)

    assert len(extracted.models) > 200
    assert len(extracted.status_flags) == 32
    assert len(extracted.status_flags2) == 20

    resolved = resolve_catalog(extracted)
    assert resolved.summary["status_flags_bits"] == 32
    assert resolved.summary["status_flags2_bits"] == 20
    assert resolved.summary["journal_events"] > 100
    assert "StarSystem" in resolved.property_writers

    star_system_writers = {w.model_name for w in resolved.property_writers["StarSystem"]}
    assert "FSDJump" in star_system_writers
    assert "Location" in star_system_writers

    # Nested sub-item dataclasses & Status helpers must classify as domain_submodel
    assert resolved.model_categories["JournalEvent"] == "base_model"
    assert resolved.model_categories["StatusTelemetry"] == "status_telemetry"
    assert resolved.summary["status_telemetry_models"] == 1
    assert resolved.model_categories["Status"] == "snapshot_model"
    assert resolved.summary["snapshot_models"] == 10
    assert resolved.model_categories["StatusFuel"] == "domain_submodel"
    assert resolved.model_categories["StatusDestination"] == "domain_submodel"
    assert resolved.model_categories["BackpackItem"] == "domain_submodel"
    assert resolved.model_categories["ShipLockerItem"] == "domain_submodel"
    assert resolved.model_categories["CargoInventoryItem"] == "domain_submodel"
    assert resolved.model_categories["ApproachSettlementStationEconomiesItem"] == "domain_submodel"
    name_writers = {w.model_name for w in resolved.property_writers["Name"]}
    assert "CargoInventoryItem" not in name_writers
    assert "BackpackItem" not in name_writers
