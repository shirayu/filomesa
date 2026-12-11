"""Persisted operator cutover and one-shot preflight contracts."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, JsonValue

from filomesa.domain.value_objects.durable_runtime_contract import CutoverState
from filomesa.domain.value_objects.identifiers import (
    CutoverId,
)
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    ArtifactDigest,
    BackupIdentity,
    DeploymentIdentity,
    EnvironmentIdentity,
    MigrationIdentity,
    PreflightNonce,
    ReleaseGeneration,
    ReleaseIdentity,
    SchemaIdentity,
    TransitionGeneration,
)


class RuntimeCutoverRecord(BaseModel):
    """One CAS-controlled release attempt in the operator ledger."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cutover_id: CutoverId
    state: CutoverState
    environment_identity: EnvironmentIdentity
    deployment_identity: DeploymentIdentity
    migration_identity: MigrationIdentity
    schema_identity: SchemaIdentity
    release_identity: ReleaseIdentity
    release_generation: ReleaseGeneration
    transition_generation: TransitionGeneration
    proof: dict[str, JsonValue]
    superseded_by: CutoverId | None = None
    created_at: datetime
    updated_at: datetime


class RuntimePreflightArtifact(BaseModel):
    """One-use proof tied to an exact cutover and deployment identity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nonce: PreflightNonce
    cutover_id: CutoverId
    artifact_digest: ArtifactDigest
    backup_identity: BackupIdentity
    environment_identity: EnvironmentIdentity
    deployment_identity: DeploymentIdentity
    migration_identity: MigrationIdentity
    schema_identity: SchemaIdentity
    issued_at: datetime
    expires_at: datetime
    consumed_at: datetime | None = None
