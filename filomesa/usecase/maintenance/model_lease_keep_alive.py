"""Backend scheduler job that aggregates active model leases and keeps providers warm."""

import logging
from collections.abc import Callable

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.model_lease_uow import SchedulerModelLeaseUnitOfWorkInterface
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
)
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseProviderFailure, ModelLeaseProviderFailureState
from filomesa.usecase.chat.load_model import LoadModelUseCase, LoadModelUseCaseRequest

logger = logging.getLogger(__name__)


class ModelLeaseKeepAliveJob:
    """Keep every model with at least one unexpired lease loaded in its provider."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], SchedulerModelLeaseUnitOfWorkInterface],
        load_model_usecase: LoadModelUseCase,
    ) -> None:
        self._uow_factory = uow_factory
        self._load_model_usecase = load_model_usecase

    @property
    def name(self) -> str:
        """Stable scheduler job name."""
        return "model_lease_keep_alive"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        """Run one keep-alive aggregation tick."""
        del context
        uow = self._uow_factory()
        async with uow:
            model_identifiers = await uow.model_lease_scheduler_query.list_active_model_identifiers()
            failures = await uow.model_lease_provider_failure.list_failures()

        await self._clear_orphaned_keep_alive_failures(uow, failures)

        processed_count = 0
        error_count = 0
        for model_identifier in model_identifiers:
            try:
                kept_alive = await self._keep_alive_one_model(uow, model_identifier)
            except AppException:
                logger.exception(
                    "Model lease keep-alive failed for model '%s'",
                    model_identifier.to_wire_value(),
                )
                error_count += 1
                continue
            if kept_alive:
                processed_count += 1

        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=processed_count,
            error_count=error_count,
        )

    async def _keep_alive_one_model(
        self,
        uow: SchedulerModelLeaseUnitOfWorkInterface,
        model_identifier: ModelIdentifier,
    ) -> bool:
        """Re-check the active lease under the shared model coordination scope, then load."""
        async with uow:
            async with uow.model_lease_coordination.lock(model_identifier):
                still_active = await uow.model_lease_scheduler_query.has_active_lease(model_identifier)
                if not still_active:
                    return False
                try:
                    await self._load_model_usecase.execute(LoadModelUseCaseRequest(model_identifier=model_identifier))
                except AppException:
                    await uow.model_lease_provider_failure.set_failure(
                        model_identifier=model_identifier,
                        state=ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED,
                    )
                    await uow.commit()
                    raise
                await uow.model_lease_provider_failure.clear_failure(model_identifier)
                await uow.commit()
        return True

    async def _clear_orphaned_keep_alive_failures(
        self,
        uow: SchedulerModelLeaseUnitOfWorkInterface,
        failures: list[ModelLeaseProviderFailure],
    ) -> None:
        """Delete ``keep-alive-failed`` rows whose model no longer has an active lease.

        The failure list only discovers candidates; each deletion re-checks the
        lease under the model lock and is conditional on the current state.
        """
        candidates = [
            failure.model_identifier
            for failure in failures
            if failure.state is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
        ]
        for model_identifier in candidates:
            async with uow:
                async with uow.model_lease_coordination.lock(model_identifier):
                    if await uow.model_lease_scheduler_query.has_active_lease(model_identifier):
                        continue
                    await uow.model_lease_provider_failure.clear_keep_alive_failure(model_identifier)
                    await uow.commit()
