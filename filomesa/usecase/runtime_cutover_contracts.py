"""Request/response contracts for the runtime cutover ledger use cases.

Split out of `operate_runtime_cutover.py` so the guarded-effect helper modules
(`runtime_cutover_preflight_effects.py`, `runtime_cutover_traffic_effects.py`) can
import `AdvanceRuntimeCutoverRequest` without a circular import back to the use
case module that imports them.
"""

from pydantic import Field, JsonValue

from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.domain.value_objects.identifiers import CutoverId, EpochTokenDigest, WriteEpochId
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    ArtifactDigest,
    BackupIdentity,
    CloseIntentId,
    DeploymentIdentity,
    EnvironmentIdentity,
    GatewayGeneration,
    MigrationIdentity,
    PreflightNonce,
    ReadbackProofIdentity,
    ReleaseGeneration,
    ReleaseIdentity,
    SchemaIdentity,
)
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CreateRuntimeCutoverRequest(UseCaseRequest):
    environment_identity: EnvironmentIdentity
    deployment_identity: DeploymentIdentity
    migration_identity: MigrationIdentity
    schema_identity: SchemaIdentity
    release_identity: ReleaseIdentity
    proof: dict[str, JsonValue] = Field(default_factory=dict)


class CreateRuntimeCutoverResponse(UseCaseResponse):
    cutover: RuntimeCutoverRecord


class SuccessorCutoverSpec(UseCaseRequest):
    deployment_identity: DeploymentIdentity
    migration_identity: MigrationIdentity
    schema_identity: SchemaIdentity
    release_identity: ReleaseIdentity
    proof: dict[str, JsonValue]


class AdvanceRuntimeCutoverRequest(UseCaseRequest):
    cutover_id: CutoverId
    command: CutoverCommand
    proof: dict[str, JsonValue]
    preflight_nonce: PreflightNonce | None = None
    artifact_digest: ArtifactDigest | None = None
    backup_identity: BackupIdentity | None = None
    successor: SuccessorCutoverSpec | None = None
    # BEGIN_OPEN_TRAFFIC: the new gateway generation whose open intent is committed.
    gateway_generation: GatewayGeneration | None = None
    # BEGIN_CLOSE_TRAFFIC: the new close intent identity being committed.
    # RETRY_CLOSE_TRAFFIC: must equal the close intent identity already committed
    # in `current.proof` -- a retry resumes the same intent, it never mints a new one.
    close_intent_id: CloseIntentId | None = None
    # CONFIRM_TRAFFIC_OPEN / CONFIRM_TRAFFIC_CLOSED: the caller-supplied authoritative
    # read-back proof, validated against the intent persisted in `current.proof`.
    readback_proof: ReadbackProofIdentity | None = None
    # RECORD_FORWARD_FIX: the new release identity for the application-only fix.
    # migration_identity and schema_identity are never touched by this command --
    # they are immutable fields carried forward automatically, so an actual schema
    # or migration change structurally requires CREATE_SUCCESSOR_CUTOVER instead.
    forward_fix_release_identity: ReleaseIdentity | None = None
    # MIGRATE: the new runtime-write epoch material to activate atomically with
    # backfill/trigger-install/nonce-consume. The raw epoch token never enters
    # this use case layer -- the CLI/presentation boundary derives
    # `RuntimeWriteEpochMaterial` (write_epoch_id + non-secret token_digest) from the
    # operator-supplied secret and only that non-secret material crosses into
    # the request, ledger `proof`, and any CLI/log output.
    write_epoch_id: WriteEpochId | None = None
    epoch_token_digest: EpochTokenDigest | None = None
    epoch_release_identity: ReleaseIdentity | None = None
    epoch_release_generation: ReleaseGeneration | None = None


class AdvanceRuntimeCutoverResponse(UseCaseResponse):
    cutover: RuntimeCutoverRecord
