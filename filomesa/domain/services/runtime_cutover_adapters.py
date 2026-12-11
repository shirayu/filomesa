"""External traffic-gateway adapter for the runtime cutover ledger.

Gateway mutation is not atomic with the operator ledger's DB transaction, so the
two-phase pattern applies: the intent (open or close) is committed to the ledger
first via the normal CAS `advance()` write, using TRAFFIC_OPENING/TRAFFIC_CLOSING as
the durable "intent committed" marker. Only afterwards does the use case call this
adapter to perform the external CAS mutation and obtain an authoritative read-back.
The adapter's own response is never sufficient on its own to advance ledger state;
the caller must additionally supply a read-back proof identity in the follow-up
confirm command, and the use case validates that proof deterministically before
persisting the confirmed state. This keeps the adapter honest under a crash: a
retry after a crash resumes from the persisted intent rather than guessing.
"""

from __future__ import annotations

from typing import Protocol

from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    CloseIntentId,
    DeploymentIdentity,
    EnvironmentIdentity,
    GatewayGeneration,
    ReadbackProofIdentity,
)


class TrafficGatewayAdapterInterface(Protocol):
    """Interface for the external traffic-routing gateway CAS operations.

    There is no real external gateway product integrated in this codebase; this
    Protocol expresses the contract shape that a production implementation and a
    fake test implementation both satisfy. A minimal production implementation
    performs genuine proof/identity validation even without a live external
    system to call, so bad proofs are still rejected.
    """

    async def commit_open_intent(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        gateway_generation: GatewayGeneration,
    ) -> None:
        """Record the intent to open traffic toward the new deployment.

        Called after the ledger has durably persisted the TRAFFIC_OPENING intent.
        """
        ...  # pragma: no cover

    async def confirm_open(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        gateway_generation: GatewayGeneration,
        readback_proof: ReadbackProofIdentity,
    ) -> bool:
        """Validate the caller-supplied read-back proof against the committed open intent.

        Returns True only when the read-back proof is authoritative for the
        gateway generation that was committed by `commit_open_intent`.
        """
        ...  # pragma: no cover

    async def commit_close_intent(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        close_intent_id: CloseIntentId,
    ) -> None:
        """Record the intent to close traffic away from the current deployment."""
        ...  # pragma: no cover

    async def confirm_close(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        deployment_identity: DeploymentIdentity,
        close_intent_id: CloseIntentId,
        readback_proof: ReadbackProofIdentity,
    ) -> bool:
        """Validate the caller-supplied read-back proof against the committed close intent.

        Returns True only when the read-back proof is authoritative for the
        close_intent_id that was committed by `commit_close_intent`.
        """
        ...  # pragma: no cover
