"""Maintenance job for deleting expired and orphaned runtime records."""

from collections.abc import Callable
from datetime import timedelta

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
    MaintenanceJobSummary,
)
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings


class CleanupExpiredRuntimeRecordsJob:
    """Delete runtime records whose configured retention has elapsed.

    Every target has its own retention setting and stays untouched while that
    setting is unset.
    """

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWorkInterface],
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._uow_factory = uow_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        """Stable scheduler job name."""
        return "cleanup_expired_runtime_records"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        """Run one cleanup batch per configured target."""
        execution = self._execution_settings_factory().cleanup_expired_runtime_records
        if execution.device_info_retention_days is None:
            return MaintenanceJobResult(
                status=MaintenanceJobStatus.SKIPPED,
                message="cleanup_expired_runtime_records has no retention configured",
            )

        uow = self._uow_factory()
        async with uow:
            now = await uow.database_clock.get_now()
            deleted_count = await uow.auth_session_device_info.delete_orphaned(
                created_before=now - timedelta(days=execution.device_info_retention_days),
                limit=execution.batch_limit,
            )
            await uow.commit()

        message = None
        if deleted_count == execution.batch_limit:
            message = "batch limit reached; more expired records may remain"

        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=deleted_count,
            message=message,
            summary=MaintenanceJobSummary(deleted_count=deleted_count),
        )
