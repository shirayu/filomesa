"""Traffic open/close two-phase and forward-fix guarded effects for the cutover ledger.

Split out of `operate_runtime_cutover.py` to stay within the repository's file
line-count limit. This module owns the five contract items assigned to this task:
`cutover.external-two-phase`, `cutover.ordered-release`, `cutover.traffic-closure`,
`cutover.forward-fix`, `cutover.successor` (successor creation itself stays in
`operate_runtime_cutover.py` since it also creates a new ledger row, not just a
guarded proof check).

Gateway mutation is not atomic with the ledger's DB transaction, so every traffic
command follows the two-phase pattern: commit the intent identity into the
persisted `proof` dict first (the ledger's own CAS write is the durability
boundary), then call the adapter for CAS + authoritative read-back confirmation.
The adapter's own response is never sufficient on its own to advance state; the
caller must additionally supply a read-back proof that this module validates
deterministically against the intent recorded in `current.proof`.
"""

from typing import NoReturn

from pydantic import BaseModel, ConfigDict, JsonValue

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.runtime_cutover_adapters import TrafficGatewayAdapterInterface
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    CloseIntentId,
    DeploymentIdentity,
    EnvironmentIdentity,
    GatewayGeneration,
)
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.usecase.runtime_cutover_contracts import AdvanceRuntimeCutoverRequest

# Keys under which the two-phase traffic intent/proof are recorded in the
# persisted `proof` dict, so a resumed operator (after a crash between the
# intent-commit CAS write and the confirm call) can read back the exact
# committed identity from `current.proof` instead of guessing.
_GATEWAY_GENERATION_PROOF_KEY = "gateway_generation"
_CLOSE_INTENT_PROOF_KEY = "close_intent_id"
_CLOSED_READBACK_PROOF_KEY = "closed_readback_proof"


class TrafficGuardedEffects:
    """Validate and perform the traffic open/close/forward-fix guarded effects."""

    def __init__(self, traffic_gateway: TrafficGatewayAdapterInterface) -> None:
        self._traffic_gateway = traffic_gateway

    async def apply(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> TrafficEffectPreparation:
        if request.command == CutoverCommand.BEGIN_OPEN_TRAFFIC:
            return self._begin_open_traffic(request, current)
        if request.command == CutoverCommand.CONFIRM_TRAFFIC_OPEN:
            return TrafficEffectPreparation(
                proof=await self._confirm_traffic_open(request, current),
                post_commit_effect=None,
            )
        if request.command == CutoverCommand.BEGIN_CLOSE_TRAFFIC:
            return self._begin_close_traffic(request, current)
        if request.command == CutoverCommand.CONFIRM_TRAFFIC_CLOSED:
            return TrafficEffectPreparation(
                proof=await self._confirm_traffic_closed(request, current),
                post_commit_effect=None,
            )
        if request.command == CutoverCommand.RETRY_CLOSE_TRAFFIC:
            return TrafficEffectPreparation(
                proof=self._retry_close_traffic(request, current),
                post_commit_effect=None,
            )
        if request.command == CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE:
            return TrafficEffectPreparation(
                proof=self._record_traffic_close_failure(request, current),
                post_commit_effect=None,
            )
        self._validate_forward_fix(request, current)
        return TrafficEffectPreparation(proof=request.proof, post_commit_effect=None)

    def _begin_open_traffic(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> TrafficEffectPreparation:
        if request.gateway_generation is None:
            _reject("Opening traffic requires a gateway generation")
        return TrafficEffectPreparation(
            proof={**request.proof, _GATEWAY_GENERATION_PROOF_KEY: request.gateway_generation},
            post_commit_effect=TrafficPostCommitEffect(
                command=request.command,
                environment_identity=current.environment_identity,
                deployment_identity=current.deployment_identity,
                gateway_generation=request.gateway_generation,
                close_intent_id=None,
            ),
        )

    async def _confirm_traffic_open(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> dict[str, JsonValue]:
        committed_generation = current.proof.get(_GATEWAY_GENERATION_PROOF_KEY)
        if not isinstance(committed_generation, str) or request.readback_proof is None:
            _reject("Confirming open traffic requires a read-back proof for the committed gateway generation")
        confirmed = await self._traffic_gateway.confirm_open(
            environment_identity=current.environment_identity,
            deployment_identity=current.deployment_identity,
            gateway_generation=committed_generation,
            readback_proof=request.readback_proof,
        )
        if not confirmed:
            _reject("Open traffic read-back proof does not match the committed gateway generation")
        return {**request.proof, _GATEWAY_GENERATION_PROOF_KEY: committed_generation}

    def _begin_close_traffic(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> TrafficEffectPreparation:
        if request.close_intent_id is None:
            _reject("Closing traffic requires a close intent identity")
        return TrafficEffectPreparation(
            proof={**request.proof, _CLOSE_INTENT_PROOF_KEY: request.close_intent_id},
            post_commit_effect=TrafficPostCommitEffect(
                command=request.command,
                environment_identity=current.environment_identity,
                deployment_identity=current.deployment_identity,
                gateway_generation=None,
                close_intent_id=request.close_intent_id,
            ),
        )

    async def _confirm_traffic_closed(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> dict[str, JsonValue]:
        committed_intent = current.proof.get(_CLOSE_INTENT_PROOF_KEY)
        if not isinstance(committed_intent, str) or request.readback_proof is None:
            _reject("Confirming closed traffic requires a read-back proof for the committed close intent")
        confirmed = await self._traffic_gateway.confirm_close(
            environment_identity=current.environment_identity,
            deployment_identity=current.deployment_identity,
            close_intent_id=committed_intent,
            readback_proof=request.readback_proof,
        )
        if not confirmed:
            _reject("Closed traffic read-back proof does not match the committed close intent")
        return {
            **request.proof,
            _CLOSE_INTENT_PROOF_KEY: committed_intent,
            _CLOSED_READBACK_PROOF_KEY: request.readback_proof,
        }

    def _retry_close_traffic(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> dict[str, JsonValue]:
        committed_intent = current.proof.get(_CLOSE_INTENT_PROOF_KEY)
        if (
            request.close_intent_id is None
            or not isinstance(committed_intent, str)
            or request.close_intent_id != committed_intent
        ):
            _reject("Retrying traffic close must reuse the same close intent identity, not a new one")
        return {**request.proof, _CLOSE_INTENT_PROOF_KEY: committed_intent}

    def _record_traffic_close_failure(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> dict[str, JsonValue]:
        # No content validation beyond state-legality, but the committed close
        # intent must survive into the failed-state proof so a subsequent
        # RETRY_CLOSE_TRAFFIC can still read it back from `current.proof`.
        committed_intent = current.proof.get(_CLOSE_INTENT_PROOF_KEY)
        if isinstance(committed_intent, str):
            return {**request.proof, _CLOSE_INTENT_PROOF_KEY: committed_intent}
        return request.proof

    def _validate_forward_fix(
        self,
        request: AdvanceRuntimeCutoverRequest,
        current: RuntimeCutoverRecord,
    ) -> None:
        closed_readback = current.proof.get(_CLOSED_READBACK_PROOF_KEY)
        if not isinstance(closed_readback, str):
            _reject("Forward-fix requires an authoritative closed-traffic proof from confirm-traffic-closed")
        if request.forward_fix_release_identity is None:
            _reject("Forward-fix requires the new application-only release identity")
        if request.forward_fix_release_identity == current.release_identity:
            _reject("Forward-fix must record a new release identity, not the same one")


def _reject(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)


class TrafficEffectPreparation(BaseModel):
    model_config = ConfigDict(frozen=True)

    proof: dict[str, JsonValue]
    post_commit_effect: TrafficPostCommitEffect | None


class TrafficPostCommitEffect(BaseModel):
    model_config = ConfigDict(frozen=True)

    command: CutoverCommand
    environment_identity: EnvironmentIdentity
    deployment_identity: DeploymentIdentity
    gateway_generation: GatewayGeneration | None
    close_intent_id: CloseIntentId | None

    async def apply(self, traffic_gateway: TrafficGatewayAdapterInterface) -> None:
        if self.command == CutoverCommand.BEGIN_OPEN_TRAFFIC:
            if self.gateway_generation is None:
                _reject("Opening traffic requires a gateway generation")
            await traffic_gateway.commit_open_intent(
                environment_identity=self.environment_identity,
                deployment_identity=self.deployment_identity,
                gateway_generation=self.gateway_generation,
            )
            return
        if self.close_intent_id is None:
            _reject("Closing traffic requires a close intent identity")
        await traffic_gateway.commit_close_intent(
            environment_identity=self.environment_identity,
            deployment_identity=self.deployment_identity,
            close_intent_id=self.close_intent_id,
        )
