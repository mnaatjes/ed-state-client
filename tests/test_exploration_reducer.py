"""Unit tests for SystemExplorationState and reduce_exploration."""

from __future__ import annotations

from ed_state_client.core.domain.exploration import SystemExplorationState, reduce_exploration


def test_exploration_reducer_lifecycle() -> None:
    st = SystemExplorationState()
    st = reduce_exploration(st, {"event": "FSDJump", "StarSystem": "Wregoe AF-A d10"})
    assert st.star_system == "Wregoe AF-A d10"

    st = reduce_exploration(st, {"event": "FSSDiscoveryScan", "BodyCount": 14})
    assert st.body_count == 14
    assert st.remaining_unscanned == 14

    st = reduce_exploration(st, {"event": "Scan", "BodyName": "Wregoe AF-A d10 A 1"})
    assert st.remaining_unscanned == 13

    st = reduce_exploration(
        st,
        {
            "event": "FSSBodySignals",
            "BodyName": "Wregoe AF-A d10 A 1",
            "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 3}],
        },
    )
    assert st.bio_bodies == {"Wregoe AF-A d10 A 1": 3}
