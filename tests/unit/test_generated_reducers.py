"""RFC 0005 4-category unit tests for compiled LocationReducer and ShipReducer."""

from __future__ import annotations

from ed_models.core.domain.events.combat.hull_damage import HullDamage
from ed_models.core.domain.events.combat.ship_targeted import ShipTargeted
from ed_models.core.domain.events.other.reservoir_replenished import ReservoirReplenished
from ed_models.core.domain.events.other.shutdown import Shutdown
from ed_models.core.domain.events.startup.load_game import LoadGame
from ed_models.core.domain.events.startup.loadout import Loadout
from ed_models.core.domain.events.station.set_user_ship_name import SetUserShipName
from ed_models.core.domain.events.station.shipyard_swap import ShipyardSwap
from ed_models.core.domain.events.travel.docked import Docked
from ed_models.core.domain.events.travel.fsd_jump import FSDJump
from ed_models.core.domain.events.travel.location import Location
from ed_models.core.domain.events.travel.undocked import Undocked
from ed_models.core.domain.status.flags import StatusFlags, StatusFlags2
from ed_models.core.domain.status.telemetry import StatusTelemetry

from ed_state_client._generated.reducers import (
    LocationState,
    ShipState,
    reduce_location,
    reduce_ship,
)

TS = "2026-12-16T00:00:00Z"


def test_location_reducer_four_rfc_0005_categories() -> None:
    # 1. Cold-Start / Startup
    s0 = LocationState()
    s1 = reduce_location(
        s0,
        Location(
            timestamp=TS,
            event="Location",
            StarSystem="Sol",
            SystemAddress=10477373803,
            Body="Earth",
            BodyID=3,
            Docked=False,
        ),
    )
    assert s1.star_system == "Sol"
    assert s1.body == "Earth"
    assert s1.docked is False

    # 2. Live Transition (Docked -> FSDJump clears station & sets docked=False)
    s2 = reduce_location(
        s1,
        Docked(
            timestamp=TS,
            event="Docked",
            StarSystem="Sol",
            SystemAddress=10477373803,
            StationName="Abraham Lincoln",
            MarketID=128666762,
        ),
    )
    assert s2.docked is True
    assert s2.station_name == "Abraham Lincoln"
    assert s2.market_id == 128666762

    # 3. Homonym / Unrelated event ignored (exact object identity preserved)
    s2_same = reduce_location(
        s2,
        ShipTargeted(timestamp=TS, event="ShipTargeted", TargetLocked=True, Ship="asp_scout"),
    )
    assert s2_same is s2

    # 4. Lifecycle Resets (Undocked, FSDJump, Shutdown)
    s3 = reduce_location(s2, Undocked(timestamp=TS, event="Undocked"))
    assert s3.docked is False
    assert s3.station_name is None
    assert s3.market_id is None
    assert s3.star_system == "Sol"

    s4 = reduce_location(
        s2,
        FSDJump(
            timestamp=TS,
            event="FSDJump",
            StarSystem="Alpha Centauri",
            SystemAddress=999,
            Body="Alpha Centauri A",
            BodyID=0,
        ),
    )
    assert s4.star_system == "Alpha Centauri"
    assert s4.docked is False
    assert s4.station_name is None

    s5 = reduce_location(s2, Shutdown(timestamp=TS, event="Shutdown"))
    assert s5.docked is False
    assert s5.station_name is None


def test_ship_reducer_four_rfc_0005_categories() -> None:
    # 1. Cold-Start / Startup (LoadGame -> Loadout)
    s0 = ShipState()
    s1 = reduce_ship(s0, LoadGame(timestamp=TS, event="LoadGame", Ship="python_nx", ShipID=4))
    assert s1.ship_type == "python_nx"
    assert s1.ship_id == 4

    s2 = reduce_ship(
        s1,
        Loadout(
            timestamp=TS,
            event="Loadout",
            Ship="python_nx",
            ShipID=4,
            ShipName="Valkyrie",
            ShipIdent="VLK-01",
            HullHealth=1.0,
        ),
    )
    assert s2.ship_name == "Valkyrie"
    assert s2.hull_health == 1.0

    # 2. Live Transitions (HullDamage, SetUserShipName, ReservoirReplenished, StatusTelemetry)
    s3 = reduce_ship(s2, HullDamage(timestamp=TS, event="HullDamage", Health=0.84))
    assert s3.hull_health == 0.84
    assert s3.ship_name == "Valkyrie"

    s4 = reduce_ship(
        s3,
        SetUserShipName(
            timestamp=TS,
            event="SetUserShipName",
            Ship="python_nx",
            ShipID=4,
            UserShipName="Starlight",
            UserShipId="STR-99",
        ),
    )
    assert s4.ship_name == "Starlight"
    assert s4.ship_ident == "STR-99"

    s5 = reduce_ship(
        s4,
        ReservoirReplenished(
            timestamp=TS,
            event="ReservoirReplenished",
            FuelMain=31.5,
            FuelReservoir=0.63,
        ),
    )
    assert s5.fuel_main == 31.5

    s6 = reduce_ship(
        s5,
        StatusTelemetry(
            flags=StatusFlags(0),
            flags2=StatusFlags2(0),
            pips=(4, 4, 4),
            firegroup=0,
            gui_focus=0,
            fuel_main=28.2,
            fuel_reservoir=0.51,
            cargo=0,
            legal_state="Clean",
        ),
    )
    assert s6.fuel_main == 28.2
    assert s6.fuel_reservoir == 0.51

    # 3. Homonym Isolation: ShipTargeted MUST NEVER overwrite player's ShipState!
    s6_same = reduce_ship(
        s6,
        ShipTargeted(timestamp=TS, event="ShipTargeted", TargetLocked=True, Ship="asp_scout"),
    )
    assert s6_same is s6
    assert s6_same.ship_type == "python_nx"

    # 4. Lifecycle Reset (ShipyardSwap clears prior vessel state)
    s7 = reduce_ship(s6, ShipyardSwap(timestamp=TS, event="ShipyardSwap"))
    assert s7 == ShipState()


def test_location_reducer_updates_body_on_supercruise_exit_and_approach_body() -> None:
    """SupercruiseExit and ApproachBody update body and body_id on LocationState."""
    from ed_models.core.domain.events.travel.approach_body import ApproachBody
    from ed_models.core.domain.events.travel.supercruise_exit import SupercruiseExit

    s0 = LocationState(
        star_system="Serda",
        system_address=13865630901721,
        body="Serda 2 h",
        body_id=27,
    )

    s1 = reduce_location(
        s0,
        SupercruiseExit(
            timestamp=TS,
            event="SupercruiseExit",
            StarSystem="Serda",
            SystemAddress=13865630901721,
            Body="Serda 3 A Ring",
            BodyID=35,
        ),
    )
    assert s1.body == "Serda 3 A Ring"
    assert s1.body_id == 35

    s2 = reduce_location(
        s1,
        ApproachBody(
            timestamp=TS,
            event="ApproachBody",
            StarSystem="Serda",
            SystemAddress=13865630901721,
            Body="Serda 3",
            BodyID=34,
        ),
    )
    assert s2.body == "Serda 3"
    assert s2.body_id == 34
