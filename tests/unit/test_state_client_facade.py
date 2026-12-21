"""End-to-end unit tests for the runtime EdStateClient facade & CQRS state engine."""

from __future__ import annotations

import pytest
from ed_models.core.domain.events.combat.hull_damage import HullDamage
from ed_models.core.domain.events.combat.ship_targeted import ShipTargeted
from ed_models.core.domain.events.startup.load_game import LoadGame
from ed_models.core.domain.events.startup.loadout import Loadout
from ed_models.core.domain.events.station.shipyard_swap import ShipyardSwap
from ed_models.core.domain.events.travel.docked import Docked
from ed_models.core.domain.events.travel.fsd_jump import FSDJump
from ed_models.core.domain.events.travel.location import Location
from ed_models.core.domain.events.travel.undocked import Undocked

from ed_state_client import GameState, create_state_client
from ed_state_client.core.domain.exceptions import DomainValidationError

TS = "2026-12-16T00:00:00Z"


def test_state_client_hydrate_apply_subscribe_and_homonym_isolation() -> None:
    client = create_state_client()
    assert client.state.sequence == 0
    assert client.location.star_system is None
    assert client.ship.ship_type is None

    observed_sequences: list[int] = []
    unsubscribe = client.subscribe(lambda st: observed_sequences.append(st.sequence))

    # Cold-start hydration replays ordered startup events
    final_startup = client.hydrate(
        [
            LoadGame(timestamp=TS, event="LoadGame", Ship="python_nx", ShipID=4),
            Loadout(
                timestamp=TS,
                event="Loadout",
                Ship="python_nx",
                ShipID=4,
                ShipName="Valkyrie",
                ShipIdent="VLK-01",
                HullHealth=1.0,
            ),
            Location(
                timestamp=TS,
                event="Location",
                StarSystem="Sol",
                SystemAddress=10477373803,
                Body="Earth",
                BodyID=3,
                Docked=False,
            ),
        ]
    )
    assert final_startup.sequence == 3
    assert observed_sequences == [1, 2, 3]
    assert client.ship.ship_name == "Valkyrie"
    assert client.location.star_system == "Sol"

    # Homonym event (ShipTargeted) triggers 0 state changes & 0 subscriber notifications
    before = client.state
    after_target = client.apply(
        ShipTargeted(timestamp=TS, event="ShipTargeted", TargetLocked=True, Ship="asp_scout")
    )
    assert after_target is before
    assert client.ship.ship_type == "python_nx"
    assert observed_sequences == [1, 2, 3]

    # Live transitions & resets
    client.apply(
        Docked(
            timestamp=TS,
            event="Docked",
            StarSystem="Sol",
            SystemAddress=10477373803,
            StationName="Abraham Lincoln",
            MarketID=128666762,
        )
    )
    assert client.location.docked is True
    assert client.location.station_name == "Abraham Lincoln"

    client.apply(Undocked(timestamp=TS, event="Undocked"))
    assert client.location.docked is False
    assert client.location.station_name is None

    client.apply(HullDamage(timestamp=TS, event="HullDamage", Health=0.75))
    assert client.ship.hull_health == 0.75

    # Unsubscribe stops future callbacks cleanly
    unsubscribe()
    unsubscribe()  # idempotent
    count_before = len(observed_sequences)
    client.apply(
        FSDJump(
            timestamp=TS,
            event="FSDJump",
            StarSystem="Alpha Centauri",
            SystemAddress=999,
            Body="Alpha Centauri A",
            BodyID=0,
        )
    )
    assert client.location.star_system == "Alpha Centauri"
    assert len(observed_sequences) == count_before

    client.apply(ShipyardSwap(timestamp=TS, event="ShipyardSwap"))
    assert client.ship.ship_type is None


def test_game_state_validates_non_negative_sequence() -> None:
    with pytest.raises(DomainValidationError, match="negative"):
        GameState(sequence=-1)


@pytest.mark.parametrize("raw_payload", [{"event": "Location"}, '{"event": "Location"}', b"{}", []])
def test_state_client_rejects_raw_unhydrated_inputs(raw_payload: object) -> None:
    """SDD-011: EdStateClient.apply() must raise DomainValidationError on raw unhydrated inputs."""
    client = create_state_client()
    with pytest.raises(DomainValidationError, match="hydrated"):
        client.apply(raw_payload)
