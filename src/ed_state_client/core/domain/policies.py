"""Package-local declarative RuleTables for ed-state-client."""

from __future__ import annotations

from dataclasses import dataclass

from ed_rules import RuleTableBuilder

from ed_state_client.core.domain.game_state import GameState


@dataclass(frozen=True, slots=True)
class StateTransitionContext:
    """Context evaluated by STATE_CLIENT_RULES at state-transition boundaries."""

    current: GameState
    updated: GameState
    prev_seq: int

    def __post_init__(self) -> None:
        if self.prev_seq < 0:
            raise ValueError("prev_seq cannot be negative")


STATE_CLIENT_RULES = (
    RuleTableBuilder("ed_state_client")
    .rule(
        "apply_event_updated_is_not_current",
        "state_changed",
        lambda ctx: ctx.updated is not ctx.current,
    )
    .rule(
        "apply_updated_sequence_prev_seq",
        "sequence_advanced",
        lambda ctx: ctx.updated.sequence != ctx.prev_seq,
    )
    .build()
)
