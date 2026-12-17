"""Pure reducer for `SystemExplorationState`."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SystemExplorationState:
    """Reactive exploration state for the current star system."""

    star_system: str | None = None
    body_count: int | None = None
    scanned_bodies: tuple[str, ...] = field(default_factory=tuple)
    bio_bodies: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.body_count is not None and self.body_count < 0:
            raise ValueError("body_count cannot be negative")

    @property
    def remaining_unscanned(self) -> int | None:
        if self.body_count is None:
            return None
        return max(0, self.body_count - len(self.scanned_bodies))


def reduce_exploration(
    state: SystemExplorationState,
    event: Any,
) -> SystemExplorationState:
    """Pure reducer for `SystemExplorationState`."""
    ev_name = getattr(event, "event", None)
    if ev_name is None and isinstance(event, dict):
        ev_name = event.get("event")

    def _get(attr: str, key: str | None = None) -> Any:
        if isinstance(event, dict):
            return event.get(key or attr)
        return getattr(event, attr, None)

    if ev_name in ("Location", "FSDJump") or (
        ev_name == "CarrierJump" and bool(_get("docked", "Docked"))
    ):
        sys_name = _get("starsystem", "StarSystem") or _get("star_system", "StarSystem")
        if sys_name and sys_name != state.star_system:
            return SystemExplorationState(star_system=str(sys_name))
        return state

    if ev_name == "FSSDiscoveryScan":
        bcount = _get("bodycount", "BodyCount") or _get("body_count", "BodyCount")
        if bcount is not None:
            return SystemExplorationState(
                star_system=state.star_system,
                body_count=int(bcount),
                scanned_bodies=state.scanned_bodies,
                bio_bodies=state.bio_bodies,
            )

    if ev_name == "Scan":
        bname = _get("bodyname", "BodyName") or _get("body_name", "BodyName")
        if bname and bname not in state.scanned_bodies:
            return SystemExplorationState(
                star_system=state.star_system,
                body_count=state.body_count,
                scanned_bodies=(*state.scanned_bodies, str(bname)),
                bio_bodies=state.bio_bodies,
            )

    if ev_name in ("FSSBodySignals", "SAASignalsFound"):
        bname = _get("bodyname", "BodyName") or _get("body_name", "BodyName")
        signals = _get("signals", "Signals") or []
        bio_cnt = 0
        for sig in signals:
            stype = sig.get("Type") if isinstance(sig, dict) else getattr(sig, "type", "")
            scount = sig.get("Count") if isinstance(sig, dict) else getattr(sig, "count", 0)
            if "Biological" in str(stype):
                bio_cnt += int(scount or 0)
        if bname and bio_cnt > 0:
            updated = dict(state.bio_bodies)
            updated[str(bname)] = bio_cnt
            return SystemExplorationState(
                star_system=state.star_system,
                body_count=state.body_count,
                scanned_bodies=state.scanned_bodies,
                bio_bodies=updated,
            )

    return state
