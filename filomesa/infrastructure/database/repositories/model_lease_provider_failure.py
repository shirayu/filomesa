"""Provider failure projection operations for the model lease repository."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLeaseProviderFailure,
    ModelLeaseProviderFailureState,
)
from filomesa.infrastructure.database.model_lease_models import ModelLeaseProviderFailureModel


class ModelLeaseProviderFailureMixin:
    """Persist the provider failure projection independently from lease state."""

    _session: AsyncSession

    async def get_db_now(self) -> datetime:  # pragma: no cover
        """Return the database clock from the concrete lease repository."""
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "get_db_now is not implemented")

    async def set_failure(
        self,
        *,
        model_identifier: ModelIdentifier,
        state: ModelLeaseProviderFailureState,
    ) -> ModelLeaseProviderFailure:
        model_id = model_identifier.to_wire_value()
        db_now = await self.get_db_now()
        persisted = await self._session.get(ModelLeaseProviderFailureModel, model_id, with_for_update=True)
        if persisted is None:
            persisted = ModelLeaseProviderFailureModel(model_id=model_id, state=state, updated_at=db_now)
            self._session.add(persisted)
        else:
            persisted.state = state
            persisted.updated_at = db_now
        return _to_provider_failure(persisted, model_identifier)

    async def clear_failure(self, model_identifier: ModelIdentifier) -> None:
        await self._session.execute(
            delete(ModelLeaseProviderFailureModel).where(
                cast(Any, ModelLeaseProviderFailureModel.model_id) == model_identifier.to_wire_value()
            )
        )

    async def clear_keep_alive_failure(self, model_identifier: ModelIdentifier) -> None:
        await self._session.execute(
            delete(ModelLeaseProviderFailureModel).where(
                cast(Any, ModelLeaseProviderFailureModel.model_id) == model_identifier.to_wire_value(),
                cast(Any, ModelLeaseProviderFailureModel.state) == ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
            )
        )

    async def list_failures(self) -> list[ModelLeaseProviderFailure]:
        result = await self._session.execute(
            select(ModelLeaseProviderFailureModel).order_by(cast(Any, ModelLeaseProviderFailureModel.model_id))
        )
        return [_to_provider_failure(model, ModelIdentifier.parse(model.model_id)) for model in result.scalars().all()]


def _to_provider_failure(
    model: ModelLeaseProviderFailureModel, model_identifier: ModelIdentifier
) -> ModelLeaseProviderFailure:
    return ModelLeaseProviderFailure(
        model_identifier=model_identifier,
        state=model.state,
        updated_at=model.updated_at,
    )
