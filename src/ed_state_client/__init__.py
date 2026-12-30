"""Public package root for `ed-state-client`."""

from __future__ import annotations

from ._generated.reducers.exploration import SystemExplorationState
from ._generated.reducers.location import LocationState
from ._generated.reducers.ship import ShipState
from .adapters.driving.state_client import EdStateClient
from .bootstrap.container import Container, create_state_client
from .core.domain.game_state import GameProcessSlice, GameState

__version__ = "0.7.2"

__all__ = [
    "Container",
    "EdStateClient",
    "GameProcessSlice",
    "GameState",
    "LocationState",
    "ShipState",
    "SystemExplorationState",
    "__version__",
    "create_state_client",
]
