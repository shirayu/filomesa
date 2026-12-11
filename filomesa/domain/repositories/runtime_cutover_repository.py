"""Repository contract for the ordered runtime cutover ledger."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import JsonValue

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


@runtime_checkable
class RuntimeCutoverCreatorRepositoryInterface(Protocol):
    async def get_db_now(self) -> datetime: ...  # pragma: no cover

    async def create_cutover(self, cutover: RuntimeCutoverRecord) -> bool: ...  # pragma: no cover


@runtime_checkable
class RuntimeCutoverRepositoryInterface(RuntimeCutoverCreatorRepositoryInterface, Protocol):
    async def get_cutover(self, cutover_id: CutoverId) -> RuntimeCutoverRecord | None: ...  # pragma: no cover

    async def get_cutover_by_environment_and_migration(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        migration_identity: MigrationIdentity,
    ) -> RuntimeCutoverRecord | None:
        """Look up a cutover by its unique (environment, migration) identity.

        Used to make CREATE_SUCCESSOR_CUTOVER idempotent under retry: a retry that
        resubmits the exact same successor spec must find the successor already
        created by a prior attempt rather than fail on the unique constraint.
        """
        ...  # pragma: no cover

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
    ) -> RuntimeCutoverRecord | None: ...  # pragma: no cover

    async def seal_preflight(self, artifact: RuntimePreflightArtifact) -> bool: ...  # pragma: no cover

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
        """Atomically consume the preflight nonce and perform the MIGRATE effect.

        Delegates to the `cutover_migrate_entrypoint` SECURITY DEFINER function
        (installed by current database artifact provisioning) so nonce consume,
        legacy backfill, protected-trigger install, and epoch activation happen
        in one operator-callable, EXECUTE-only surface instead of raw DML the
        operator role could otherwise issue directly against control tables.
        Returns `false` when the nonce is absent, expired, already consumed,
        bound to a different cutover identity quadruple, or `artifact_digest`
        does not match the digest recorded at SEAL_PREFLIGHT time (a tampered
        artifact); no partial effect is observable in that case because the
        entire statement is one function call inside the caller's transaction.
        """
        ...  # pragma: no cover

    async def expire_preflight(
        self,
        *,
        cutover_id: CutoverId,
        db_now: datetime,
    ) -> bool: ...  # pragma: no cover
