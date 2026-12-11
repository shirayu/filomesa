"""Control revision fence operations for the model lease repository."""

from typing import NoReturn

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.domain.value_objects.model_lease import (
    ModelLeaseControlRevision,
    ModelLeaseErrorKind,
)
from filomesa.infrastructure.database.model_lease_models import ModelLeaseControlModel


class ModelLeaseControlMixin:
    """Provide control-row locking and expected-revision validation."""

    _session: AsyncSession

    @staticmethod
    def _raise_control_revision_conflict() -> NoReturn:
        raise AppException(
            ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT,
            "Model lease control revision is stale",
            context={"lease_error": ModelLeaseErrorKind.CONTROL_REVISION_CONFLICT.value},
        )

    async def _get_control(self, *, user_id: UserId, model_id: WireModelId) -> ModelLeaseControlModel | None:
        return await self._session.get(ModelLeaseControlModel, (user_id, model_id), with_for_update=True)

    async def _get_or_create_control(
        self,
        *,
        user_id: UserId,
        model_id: WireModelId,
        expected_control_revision: ModelLeaseControlRevision | None,
    ) -> ModelLeaseControlModel:
        control = await self._get_control(user_id=user_id, model_id=model_id)
        if control is None:
            if expected_control_revision is not None:
                self._raise_control_revision_conflict()
            control = ModelLeaseControlModel(user_id=user_id, model_id=model_id, control_revision=1)
            self._session.add(control)
        elif expected_control_revision is not None and control.control_revision != expected_control_revision:
            self._raise_control_revision_conflict()
        return control
