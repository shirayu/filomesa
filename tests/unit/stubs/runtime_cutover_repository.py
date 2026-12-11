"""In-memory runtime cutover repository."""

from datetime import UTC, datetime

from pydantic import JsonValue

from filomesa.domain.repositories.runtime_cutover_repository import RuntimeCutoverRepositoryInterface
from filomesa.domain.value_objects.durable_runtime_contract import CutoverState
from filomesa.domain.value_objects.identifiers import (
    CutoverId,
    EpochTokenDigest,
    WriteEpochId,
)
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    ArtifactDigest,
    EnvironmentIdentity,
    MigrationIdentity,
    PreflightNonce,
    ReleaseGeneration,
    ReleaseIdentity,
    TransitionGeneration,
)
from filomesa.domain.value_objects.runtime_cutover_state import (
    RuntimeCutoverRecord,
    RuntimePreflightArtifact,
)


class StubRuntimeCutoverRepository(RuntimeCutoverRepositoryInterface):
    def __init__(self) -> None:
        self.db_now = datetime(2026, 7, 23, tzinfo=UTC)
        self.cutovers: dict[CutoverId, RuntimeCutoverRecord] = {}
        self.preflights: dict[PreflightNonce, RuntimePreflightArtifact] = {}
        self.activated_epochs: list[tuple[WriteEpochId, str, ReleaseIdentity, ReleaseGeneration]] = []

    async def get_db_now(self) -> datetime:
        return self.db_now

    async def get_cutover(self, cutover_id: CutoverId) -> RuntimeCutoverRecord | None:
        return self.cutovers.get(cutover_id)

    async def get_cutover_by_environment_and_migration(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        migration_identity: MigrationIdentity,
    ) -> RuntimeCutoverRecord | None:
        for cutover in self.cutovers.values():
            if (
                cutover.environment_identity == environment_identity
                and cutover.migration_identity == migration_identity
            ):
                return cutover
        return None

    async def create_cutover(self, cutover: RuntimeCutoverRecord) -> bool:
        if cutover.cutover_id in self.cutovers:
            return False
        self.cutovers[cutover.cutover_id] = cutover
        return True

    async def advance(
        self,
        *,
        cutover_id: CutoverId,
        expected_state: CutoverState,
        expected_transition_generation: TransitionGeneration,
        next_state: CutoverState,
        next_release_generation: ReleaseGeneration,
        proof: dict[str, JsonValue],
        superseded_by: CutoverId | None = None,
        next_release_identity: ReleaseIdentity | None = None,
    ) -> RuntimeCutoverRecord | None:
        current = self.cutovers.get(cutover_id)
        if (
            current is None
            or current.state != expected_state
            or current.transition_generation != expected_transition_generation
        ):
            return None
        update: dict[str, object] = {
            "state": next_state,
            "release_generation": next_release_generation,
            "transition_generation": expected_transition_generation + 1,
            "proof": proof,
            "superseded_by": superseded_by,
            "updated_at": self.db_now,
        }
        if next_release_identity is not None:
            update["release_identity"] = next_release_identity
        updated = current.model_copy(update=update)
        self.cutovers[cutover_id] = updated
        return updated

    async def seal_preflight(self, artifact: RuntimePreflightArtifact) -> bool:
        if artifact.nonce in self.preflights:
            return False
        self.preflights[artifact.nonce] = artifact
        return True

    async def migrate_durable_runtime_state(
        self,
        *,
        nonce: PreflightNonce,
        cutover: RuntimeCutoverRecord,
        artifact_digest: ArtifactDigest,
        db_now: datetime,
        write_epoch_id: WriteEpochId,
        token_digest: EpochTokenDigest,
        release_identity: ReleaseIdentity,
        release_generation: ReleaseGeneration,
    ) -> bool:
        artifact = self.preflights.get(nonce)
        if (
            artifact is None
            or artifact.consumed_at is not None
            or artifact.expires_at <= db_now
            or artifact.cutover_id != cutover.cutover_id
            or artifact.environment_identity != cutover.environment_identity
            or artifact.deployment_identity != cutover.deployment_identity
            or artifact.migration_identity != cutover.migration_identity
            or artifact.schema_identity != cutover.schema_identity
            or artifact.artifact_digest != artifact_digest
        ):
            return False
        self.preflights[nonce] = artifact.model_copy(update={"consumed_at": db_now})
        self.activated_epochs.append((write_epoch_id, token_digest, release_identity, release_generation))
        return True

    async def expire_preflight(self, *, cutover_id: CutoverId, db_now: datetime) -> bool:
        for nonce, artifact in self.preflights.items():
            if artifact.cutover_id == cutover_id and artifact.expires_at <= db_now and artifact.consumed_at is None:
                self.preflights[nonce] = artifact.model_copy(update={"consumed_at": db_now})
                return True
        return False
