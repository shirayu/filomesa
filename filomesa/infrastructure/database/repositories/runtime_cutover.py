"""PostgreSQL adapter for ordered runtime cutover transitions."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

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
from filomesa.infrastructure.database.current_artifacts import (
    CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION,
)
from filomesa.infrastructure.database.durable_runtime_models import (
    RuntimeCutoverModel,
    RuntimePreflightArtifactModel,
)
from filomesa.infrastructure.database.repositories.durable_action_conversion import affected_rows

_CUTOVER_ID = cast(Any, RuntimeCutoverModel.id)
_CUTOVER_STATE = cast(Any, RuntimeCutoverModel.state)
_CUTOVER_TRANSITION_GENERATION = cast(Any, RuntimeCutoverModel.transition_generation)
_PREFLIGHT_NONCE = cast(Any, RuntimePreflightArtifactModel.nonce)
_PREFLIGHT_CUTOVER_ID = cast(Any, RuntimePreflightArtifactModel.cutover_id)
_PREFLIGHT_EXPIRES_AT = cast(Any, RuntimePreflightArtifactModel.expires_at)
_PREFLIGHT_CONSUMED_AT = cast(Any, RuntimePreflightArtifactModel.consumed_at)


class RuntimeCutoverRepositoryImpl(RuntimeCutoverRepositoryInterface):
    """Apply ledger changes only through generation-fenced statements."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_db_now(self) -> datetime:
        return (await self._session.execute(select(func.now()))).scalar_one()

    async def get_cutover(self, cutover_id: CutoverId) -> RuntimeCutoverRecord | None:
        model = await self._session.get(RuntimeCutoverModel, cutover_id)
        return _to_cutover(model) if model is not None else None

    async def get_cutover_by_environment_and_migration(
        self,
        *,
        environment_identity: EnvironmentIdentity,
        migration_identity: MigrationIdentity,
    ) -> RuntimeCutoverRecord | None:
        result = await self._session.execute(
            select(RuntimeCutoverModel).where(
                cast(Any, RuntimeCutoverModel.environment_identity) == environment_identity,
                cast(Any, RuntimeCutoverModel.migration_identity) == migration_identity,
            )
        )
        model = result.scalar_one_or_none()
        return _to_cutover(model) if model is not None else None

    async def create_cutover(self, cutover: RuntimeCutoverRecord) -> bool:
        values = cutover.model_dump()
        values["id"] = values.pop("cutover_id")
        result = await self._session.execute(insert(RuntimeCutoverModel).values(**values).on_conflict_do_nothing())
        return affected_rows(result) == 1

    async def advance(
        self,
        *,
        cutover_id: CutoverId,
        expected_state: CutoverState,
        expected_transition_generation: TransitionGeneration,
        next_state: CutoverState,
        next_release_generation: ReleaseGeneration,
        proof: dict[str, Any],
        superseded_by: CutoverId | None = None,
        next_release_identity: ReleaseIdentity | None = None,
    ) -> RuntimeCutoverRecord | None:
        values: dict[str, Any] = {
            "state": next_state,
            "release_generation": next_release_generation,
            "transition_generation": expected_transition_generation + 1,
            "proof": proof,
            "superseded_by": superseded_by,
            "updated_at": func.now(),
        }
        if next_release_identity is not None:
            values["release_identity"] = next_release_identity
        result = await self._session.execute(
            update(RuntimeCutoverModel)
            .where(
                _CUTOVER_ID == cutover_id,
                _CUTOVER_STATE == expected_state,
                _CUTOVER_TRANSITION_GENERATION == expected_transition_generation,
            )
            .values(**values)
            .returning(RuntimeCutoverModel)
        )
        model = result.scalar_one_or_none()
        return _to_cutover(model) if model is not None else None

    async def seal_preflight(self, artifact: RuntimePreflightArtifact) -> bool:
        result = await self._session.execute(
            insert(RuntimePreflightArtifactModel).values(**artifact.model_dump()).on_conflict_do_nothing()
        )
        return affected_rows(result) == 1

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
        # lint: raw-sql-exempt - PostgreSQL SECURITY DEFINER function owns atomic runtime cutover migration.
        result = await self._session.execute(
            text(
                f"SELECT {CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION}(:nonce, :cutover_id, :environment_identity, "
                ":deployment_identity, :migration_identity, :schema_identity, :artifact_digest, :db_now, "
                ":write_epoch_id, :token_digest, :release_identity, :release_generation)"
            ),
            {
                "nonce": nonce,
                "cutover_id": cutover.cutover_id,
                "environment_identity": cutover.environment_identity,
                "deployment_identity": cutover.deployment_identity,
                "migration_identity": cutover.migration_identity,
                "schema_identity": cutover.schema_identity,
                "artifact_digest": artifact_digest,
                "db_now": db_now,
                "write_epoch_id": write_epoch_id,
                "token_digest": token_digest,
                "release_identity": release_identity,
                "release_generation": release_generation,
            },
        )
        return cast(bool, result.scalar_one())

    async def expire_preflight(
        self,
        *,
        cutover_id: CutoverId,
        db_now: datetime,
    ) -> bool:
        result = await self._session.execute(
            update(RuntimePreflightArtifactModel)
            .where(
                _PREFLIGHT_CUTOVER_ID == cutover_id,
                _PREFLIGHT_EXPIRES_AT <= db_now,
                _PREFLIGHT_CONSUMED_AT.is_(None),
            )
            .values(consumed_at=db_now)
        )
        return affected_rows(result) == 1


def _to_cutover(model: RuntimeCutoverModel) -> RuntimeCutoverRecord:
    return RuntimeCutoverRecord(
        cutover_id=model.id,
        state=model.state,
        environment_identity=model.environment_identity,
        deployment_identity=model.deployment_identity,
        migration_identity=model.migration_identity,
        schema_identity=model.schema_identity,
        release_identity=model.release_identity,
        release_generation=model.release_generation,
        transition_generation=model.transition_generation,
        proof=model.proof,
        superseded_by=model.superseded_by,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )
