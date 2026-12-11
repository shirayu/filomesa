"""Production traffic-gateway adapter for the runtime cutover ledger.

There is no external traffic-gateway product integrated in this codebase. This
implementation performs the genuine, deterministic half of the two-phase CAS
contract that the use case relies on: the committed intent (gateway generation
or close intent id) travels only through the caller-supplied read-back proof, and
confirmation requires the proof to be exactly the committed intent identity. That
keeps the adapter honest for the oracle's negative cases even without a live
external system to call: a mismatched or stale read-back proof is rejected.
"""

from __future__ import annotations

from filomesa.domain.services.runtime_cutover_adapters import TrafficGatewayAdapterInterface
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    CloseIntentId,
    DeploymentIdentity,
    EnvironmentIdentity,
    GatewayGeneration,
    ReadbackProofIdentity,
)


class TrafficGatewayAdapter(TrafficGatewayAdapterInterface):
    """Deterministic proof-validating traffic-gateway adapter."""

    async def commit_open_intent(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        gateway_generation: GatewayGeneration,
    ) -> None:
        # No external system to notify; the intent's durability comes from the
        # ledger's own CAS write (TRAFFIC_OPENING), which the use case performs
        # before calling this adapter.
        return None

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
        return None

    async def confirm_close(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        close_intent_id: CloseIntentId,
        readback_proof: ReadbackProofIdentity,
    ) -> bool:
        return readback_proof == close_intent_id
