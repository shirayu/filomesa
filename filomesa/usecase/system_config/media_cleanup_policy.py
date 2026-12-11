"""Use case for updating the administrator media cleanup policy."""

from __future__ import annotations

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.media_cleanup_policy import SystemMediaCleanupPolicy
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.system_config._shared import load_current_config, persist_config


class UpdateMediaCleanupPolicyUseCaseRequest(UseCaseRequest):
    """Request payload for updating the administrator media cleanup policy."""

    media_cleanup_policy: SystemMediaCleanupPolicy


class UpdateMediaCleanupPolicyUseCaseResponse(UseCaseResponse):
    """Response payload for the updated system configuration."""

    config: SystemConfig


class UpdateMediaCleanupPolicyUseCase(
    BaseUseCase[UpdateMediaCleanupPolicyUseCaseRequest, UpdateMediaCleanupPolicyUseCaseResponse],
):
    """Persist the administrator-owned media cleanup policy."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(self, request: UpdateMediaCleanupPolicyUseCaseRequest) -> UpdateMediaCleanupPolicyUseCaseResponse:
        """Update only the media cleanup policy region."""
        async with self._uow:
            current_config = await load_current_config(self._uow)
            config = current_config.model_copy(update={"media_cleanup_policy": request.media_cleanup_policy})
            updated_config = await persist_config(self._uow, config)
            return UpdateMediaCleanupPolicyUseCaseResponse(config=updated_config)
