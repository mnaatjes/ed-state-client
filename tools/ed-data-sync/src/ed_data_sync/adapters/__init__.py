"""Pluggable AcquisitionAdapter protocol and registry dispatch (RFC 0003 §3.1)."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ed_data_sync.adapters.sqlite_backup import SqliteBackupAdapter
from ed_data_sync.models import AdapterMetadata, SourceSpec, StagingError


class AcquisitionAdapter(Protocol):
    """Contract implemented by all pluggable ed-data-sync format adapters."""

    name: str

    def acquire(
        self,
        source: SourceSpec,
        origin_uri: str,
        dest_tmp: Path,
    ) -> AdapterMetadata:
        """Stage origin_uri into dest_tmp and return extracted provenance metadata."""


ADAPTER_REGISTRY: dict[str, AcquisitionAdapter] = {
    "sqlite_backup": SqliteBackupAdapter(),
}


def get_adapter(adapter_name: str) -> AcquisitionAdapter:
    """Return the registered AcquisitionAdapter for adapter_name or fail fast."""
    adapter = ADAPTER_REGISTRY.get(adapter_name)
    if adapter is None:
        available = ", ".join(sorted(ADAPTER_REGISTRY.keys()))
        raise StagingError(
            f"Unknown acquisition adapter '{adapter_name}'. Registered adapters: [{available}]"
        )
    return adapter
