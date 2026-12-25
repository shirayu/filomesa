"""SQLAlchemy persistence adapter for backend-owned model leases."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.model_lease_repository import ModelLeaseRepositoryInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    MODEL_LEASE_TTL,
    ModelLease,
    ModelLeaseCommandId,
    ModelLeaseCommandResult,
    ModelLeaseControl,
    ModelLeaseControlRevision,
    ModelLeaseId,
    ModelLeaseListProjection,
    ModelLeaseOwnerId,
    generate_model_lease_id,
)
from filomesa.infrastructure.database.model_lease_models import (
    ModelLeaseCommandModel,
    ModelLeaseControlModel,
    ModelLeaseModel,
)
from filomesa.infrastructure.database.repositories.model_lease_control import (
    ModelLeaseControlMixin,
)
from filomesa.infrastructure.database.repositories.model_lease_provider_failure import (
    ModelLeaseProviderFailureMixin,
)


class ModelLeaseRepositoryImpl(ModelLeaseControlMixin, ModelLeaseProviderFailureMixin, ModelLeaseRepositoryInterface):
    """Persist lease state and acquire retry snapshots in one UoW session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_db_now(self) -> datetime:
        """Read the database server clock used for all expiry decisions."""
        return cast(datetime, (await self._session.execute(select(func.clock_timestamp()))).scalar_one())

    async def get_by_lease_id(self, lease_id: ModelLeaseId) -> ModelLease | None:
        model = await self._session.get(ModelLeaseModel, lease_id)
        return _to_lease(model) if model is not None else None

    async def get_acquire_command(
        self,
        *,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
        command_id: ModelLeaseCommandId,
    ) -> ModelLeaseCommandResult | None:
        model_id = model_identifier.to_wire_value()
        result = await self._session.execute(
            select(ModelLeaseCommandModel).where(
                cast(Any, ModelLeaseCommandModel.user_id) == user_id,
                cast(Any, ModelLeaseCommandModel.owner_id) == owner_id,
                cast(Any, ModelLeaseCommandModel.model_id) == model_id,
                cast(Any, ModelLeaseCommandModel.command_id) == command_id,
            )
        )
        command = result.scalar_one_or_none()
        if command is None:
            return None
        return ModelLeaseCommandResult(
            user_id=command.user_id,
            owner_id=command.owner_id,
            model_identifier=ModelIdentifier.parse(command.model_id),
            command_id=command.command_id,
            lease_id=command.lease_id,
            control_revision=command.control_revision,
            expires_at=command.expires_at,
        )

    async def acquire(
        self,
        *,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
        command_id: ModelLeaseCommandId,
        expected_control_revision: ModelLeaseControlRevision | None = None,
    ) -> ModelLease:
        model_id = model_identifier.to_wire_value()
        control = await self._get_or_create_control(
            user_id=user_id,
            model_id=model_id,
            expected_control_revision=expected_control_revision,
        )
        previous_command = await self.get_acquire_command(
            user_id=user_id,
            owner_id=owner_id,
            model_identifier=model_identifier,
            command_id=command_id,
        )
        if previous_command is not None:
            if previous_command.control_revision != control.control_revision:
                self._raise_control_revision_conflict()
            return previous_command.as_lease()

        db_now = await self.get_db_now()
        result = await self._session.execute(
            select(ModelLeaseModel)
            .where(
                cast(Any, ModelLeaseModel.user_id) == user_id,
                cast(Any, ModelLeaseModel.owner_id) == owner_id,
                cast(Any, ModelLeaseModel.model_id) == model_id,
            )
            .with_for_update()
        )
        persisted = result.scalar_one_or_none()
        if persisted is None:
            persisted = ModelLeaseModel(
                user_id=user_id,
                model_id=model_id,
                owner_id=owner_id,
                control_revision=control.control_revision,
                expires_at=db_now + MODEL_LEASE_TTL,
            )
            self._session.add(persisted)
        elif persisted.expires_at <= db_now:
            persisted.lease_id = generate_model_lease_id()
            persisted.expires_at = db_now + MODEL_LEASE_TTL

        lease = _to_lease(persisted)
        self._session.add(
            ModelLeaseCommandModel(
                user_id=user_id,
                owner_id=owner_id,
                model_id=model_id,
                command_id=command_id,
                lease_id=lease.lease_id,
                control_revision=lease.control_revision,
                expires_at=lease.expires_at,
            )
        )
        return lease

    async def renew(
        self,
        *,
        lease_id: ModelLeaseId,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
    ) -> ModelLease | None:
        persisted = await self._session.get(ModelLeaseModel, lease_id, with_for_update=True)
        if persisted is None:
            return None
        db_now = await self.get_db_now()
        if (
            persisted.user_id != user_id
            or persisted.owner_id != owner_id
            or persisted.model_id != model_identifier.to_wire_value()
            or persisted.expires_at <= db_now
        ):
            return None
        persisted.expires_at = db_now + MODEL_LEASE_TTL
        return _to_lease(persisted)

    async def release(
        self,
        *,
        lease_id: ModelLeaseId,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
    ) -> bool:
        model_id = model_identifier.to_wire_value()
        db_now = await self.get_db_now()
        result = await self._session.execute(
            delete(ModelLeaseModel).where(
                cast(Any, ModelLeaseModel.lease_id) == lease_id,
                cast(Any, ModelLeaseModel.user_id) == user_id,
                cast(Any, ModelLeaseModel.owner_id) == owner_id,
                cast(Any, ModelLeaseModel.model_id) == model_id,
                cast(Any, ModelLeaseModel.expires_at) > db_now,
            )
        )
        return cast(Any, result).rowcount == 1

    async def delete_expired(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` leases that expired before the cutoff.

        Rows locked by a concurrent lease operation are left for a later run.
        Acquire command snapshots are retained: they answer a retried command
        for as long as the caller can send it.
        """
        candidates = await self._session.execute(
            select(cast(Any, ModelLeaseModel.lease_id))
            .where(cast(Any, ModelLeaseModel.expires_at) < expired_before)
            .order_by(cast(Any, ModelLeaseModel.expires_at))
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        expired: list[ModelLeaseId] = list(candidates.scalars().all())
        if not expired:
            return 0
        result = await self._session.execute(
            delete(ModelLeaseModel).where(cast(Any, ModelLeaseModel.lease_id).in_(expired))
        )
        return cast(Any, result).rowcount

    async def release_all(
        self,
        *,
        user_id: UserId,
        model_identifier: ModelIdentifier,
        expected_control_revision: ModelLeaseControlRevision,
    ) -> tuple[int, ModelLeaseControl]:
        model_id = model_identifier.to_wire_value()
        control = await self._get_control(user_id=user_id, model_id=model_id)
        if control is None or control.control_revision != expected_control_revision:
            self._raise_control_revision_conflict()

        result = await self._session.execute(
            delete(ModelLeaseModel).where(
                cast(Any, ModelLeaseModel.user_id) == user_id,
                cast(Any, ModelLeaseModel.model_id) == model_id,
            )
        )
        control.control_revision += 1
        return cast(Any, result).rowcount, _to_control(control)

    async def list_active(self, *, user_id: UserId) -> list[ModelLease]:
        db_now = await self.get_db_now()
        result = await self._session.execute(
            select(ModelLeaseModel)
            .where(cast(Any, ModelLeaseModel.user_id) == user_id, cast(Any, ModelLeaseModel.expires_at) > db_now)
            .order_by(cast(Any, ModelLeaseModel.model_id))
        )
        return [_to_lease(model) for model in result.scalars().all()]

    async def list_projection(
        self,
        *,
        user_id: UserId,
        model_identifier: ModelIdentifier | None = None,
    ) -> ModelLeaseListProjection:
        db_now = await self.get_db_now()
        control_query = select(ModelLeaseControlModel).where(cast(Any, ModelLeaseControlModel.user_id) == user_id)
        lease_query = select(ModelLeaseModel).where(
            cast(Any, ModelLeaseModel.user_id) == user_id,
            cast(Any, ModelLeaseModel.expires_at) > db_now,
        )
        if model_identifier is not None:
            model_id = model_identifier.to_wire_value()
            control_query = control_query.where(cast(Any, ModelLeaseControlModel.model_id) == model_id)
            lease_query = lease_query.where(cast(Any, ModelLeaseModel.model_id) == model_id)
        controls_result = await self._session.execute(
            control_query.order_by(cast(Any, ModelLeaseControlModel.model_id))
        )
        leases_result = await self._session.execute(lease_query.order_by(cast(Any, ModelLeaseModel.model_id)))
        return ModelLeaseListProjection(
            leases=[_to_lease(model) for model in leases_result.scalars().all()],
            controls=[_to_control(model) for model in controls_result.scalars().all()],
        )

    async def list_active_model_identifiers(self) -> list[ModelIdentifier]:
        db_now = await self.get_db_now()
        result = await self._session.execute(
            select(ModelLeaseModel)
            .where(cast(Any, ModelLeaseModel.expires_at) > db_now)
            .order_by(cast(Any, ModelLeaseModel.model_id))
        )
        model_ids = {model.model_id for model in result.scalars().all()}
        return [ModelIdentifier.parse(model_id) for model_id in sorted(model_ids)]

    async def has_active_lease(self, model_identifier: ModelIdentifier) -> bool:
        db_now = await self.get_db_now()
        result = await self._session.execute(
            select(ModelLeaseModel)
            .where(
                cast(Any, ModelLeaseModel.model_id) == model_identifier.to_wire_value(),
                cast(Any, ModelLeaseModel.expires_at) > db_now,
            )
            .limit(1)
        )
        return result.scalars().first() is not None


def _to_lease(model: ModelLeaseModel) -> ModelLease:
    return ModelLease(
        lease_id=model.lease_id,
        user_id=model.user_id,
        model_identifier=ModelIdentifier.parse(model.model_id),
        owner_id=model.owner_id,
        control_revision=model.control_revision,
        expires_at=model.expires_at,
    )


def _to_control(model: ModelLeaseControlModel) -> ModelLeaseControl:
    return ModelLeaseControl(
        user_id=model.user_id,
        model_identifier=ModelIdentifier.parse(model.model_id),
        control_revision=model.control_revision,
    )
