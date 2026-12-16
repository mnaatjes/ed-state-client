"""Composition root wiring adapters and interactors into executable runtime services."""

from __future__ import annotations

from ..adapters.driven.in_memory_state_store import InMemoryStateStoreAdapter
from ..adapters.driven.system_probe import OsSystemProbeAdapter
from ..adapters.driving.cli_health import CliHealthAdapter
from ..adapters.driving.state_client import EdStateClient
from ..core.domain.game_state import GameState
from ..core.ports.driven.probe_port import SystemProbePort
from ..core.ports.driven.state_store_port import StateStorePort
from ..core.ports.driving.health_port import GetHealthPort
from ..core.ports.driving.state_port import ApplyEventPort, GetGameStatePort
from ..core.use_cases.apply_event import ProcessEventUseCase
from ..core.use_cases.check_health import CheckHealthUseCase
from ..core.use_cases.get_game_state import GetGameStateUseCase


class Container:
    """Dependency injection container and composition root.

    Wires concrete adapters to use cases and enforces interface contracts.
    """

    def __init__(self, service_name: str = "ed-state-client") -> None:
        self.service_name = service_name

    def build_system_probe(self) -> SystemProbePort:
        """Instantiates concrete driven adapter."""
        adapter = OsSystemProbeAdapter()
        assert isinstance(adapter, SystemProbePort), "Adapter must satisfy SystemProbePort"
        return adapter

    def build_health_use_case(self) -> GetHealthPort:
        """Instantiates use case interactor with injected driven adapter."""
        probe = self.build_system_probe()
        use_case = CheckHealthUseCase(probe=probe, service_name=self.service_name)
        assert isinstance(use_case, GetHealthPort), "Use case must satisfy GetHealthPort"
        return use_case

    def build_cli_health_adapter(self) -> CliHealthAdapter:
        """Instantiates driving adapter with injected use case."""
        use_case = self.build_health_use_case()
        return CliHealthAdapter(health_service=use_case)

    def build_state_client(self, initial_state: GameState | None = None) -> EdStateClient:
        """Wires InMemoryStateStoreAdapter and CQRS use cases into an EdStateClient facade."""
        store: StateStorePort = InMemoryStateStoreAdapter(initial_state=initial_state)
        assert isinstance(store, StateStorePort), "Adapter must satisfy StateStorePort"

        apply_uc: ApplyEventPort = ProcessEventUseCase(state_store=store)
        get_uc: GetGameStatePort = GetGameStateUseCase(state_store=store)
        assert isinstance(apply_uc, ApplyEventPort), "Use case must satisfy ApplyEventPort"
        assert isinstance(get_uc, GetGameStatePort), "Use case must satisfy GetGameStatePort"

        return EdStateClient(apply_event=apply_uc, get_game_state=get_uc)


def create_state_client(initial_state: GameState | None = None) -> EdStateClient:
    """Convenience factory returning a wired EdStateClient instance."""
    return Container().build_state_client(initial_state=initial_state)
