"""Standardized facade compliance tests (FAC-01, FAC-04, FAC-10)."""

from __future__ import annotations

from pathlib import Path

import ed_state_client


def test_facade_invariants_fac01_fac04_fac10() -> None:
    """FAC-01, FAC-04, FAC-10: __all__ sorted, all slice types exported, no cli_health."""
    assert "__version__" in ed_state_client.__all__
    assert list(ed_state_client.__all__) == sorted(ed_state_client.__all__)

    client = ed_state_client.create_state_client()
    for slice_name, slice_obj in client.slices.items():
        cls_name = type(slice_obj).__name__
        assert cls_name in ed_state_client.__all__, (
            f"Slice '{slice_name}' ({cls_name}) missing from ed_state_client.__all__"
        )

    cli_health = Path(ed_state_client.__file__).parent / "adapters" / "driving" / "cli_health.py"
    assert not cli_health.exists()
