"""Fake traffic-gateway adapter for runtime cutover unit tests."""

from collections.abc import Callable

from filomesa.domain.services.runtime_cutover_adapters import TrafficGatewayAdapterInterface
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    CloseIntentId,
    DeploymentIdentity,
    EnvironmentIdentity,
    GatewayGeneration,
    ReadbackProofIdentity,
)


class FakeTrafficGatewayAdapter(TrafficGatewayAdapterInterface):
    """In-memory traffic-gateway adapter matching the production CAS/read-back contract.

    Confirmation still requires the caller's read-back proof to equal the intent
    identity that was committed, exactly like the production adapter -- this is
    not a stub that always succeeds.
    """

    def __init__(
        self,
        *,
        on_commit_open: Callable[[GatewayGeneration], None] | None = None,
        on_commit_close: Callable[[CloseIntentId], None] | None = None,
    ) -> None:
        self.open_commits: list[tuple[EnvironmentIdentity, DeploymentIdentity, GatewayGeneration]] = []
        self.close_commits: list[tuple[EnvironmentIdentity, DeploymentIdentity, CloseIntentId]] = []
        self._on_commit_open = on_commit_open
        self._on_commit_close = on_commit_close

    async def commit_open_intent(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        gateway_generation: GatewayGeneration,
    ) -> None:
        self.open_commits.append((environment_identity, deployment_identity, gateway_generation))
        if self._on_commit_open is not None:
            self._on_commit_open(gateway_generation)

    async def confirm_open(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        gateway_generation: GatewayGeneration,
        readback_proof: ReadbackProofIdentity,
    ) -> bool:
        return readback_proof == gateway_generation

    async def commit_close_intent(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        close_intent_id: CloseIntentId,
    ) -> None:
        self.close_commits.append((environment_identity, deployment_identity, close_intent_id))
        if self._on_commit_close is not None:
            self._on_commit_close(close_intent_id)

    async def confirm_close(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        close_intent_id: CloseIntentId,
        readback_proof: ReadbackProofIdentity,
    ) -> bool:
        return readback_proof == close_intent_id
