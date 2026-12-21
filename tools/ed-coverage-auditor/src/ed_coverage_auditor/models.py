"""Immutable IR models for ed-coverage-auditor."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CoverageOpportunity:
    """One aggregated reducer variance or unmapped-key observation."""

    variance_type: str
    event_name: str
    reducer_name: str
    property_name: str
    count: int


@dataclass(frozen=True)
class CoverageAuditSuite:
    """Deterministic audit output bundle."""

    snapshot_id: str
    snapshot_sha256: str
    total_variances: int
    opportunities: tuple[CoverageOpportunity, ...]
