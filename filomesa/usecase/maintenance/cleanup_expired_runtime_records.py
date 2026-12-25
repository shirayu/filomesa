"""Maintenance job for deleting expired and orphaned runtime records."""

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
    MaintenanceJobSummary,
)
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings


async def _delete_auth_sessions(uow: UnitOfWorkInterface, cutoff: datetime, limit: int) -> int:
    # Access rows first: a token family's refresh rows are judged by what is left.
    access_count = await uow.auth_session.delete_expired(expired_before=cutoff, limit=limit)
    refresh_count = await uow.refresh_session.delete_dead_families(expired_before=cutoff, limit=limit)
    return access_count + refresh_count


async def _delete_device_labels(uow: UnitOfWorkInterface, cutoff: datetime, limit: int) -> int:
    return await uow.auth_session_device_info.delete_orphaned(created_before=cutoff, limit=limit)


async def _delete_model_leases(uow: UnitOfWorkInterface, cutoff: datetime, limit: int) -> int:
    return await uow.model_lease_cleanup.delete_expired(expired_before=cutoff, limit=limit)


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
        targets: list[tuple[int | None, Callable[[UnitOfWorkInterface, datetime, int], Awaitable[int]]]] = [
            (execution.auth_session_retention_days, _delete_auth_sessions),
            (execution.device_info_retention_days, _delete_device_labels),
            (execution.model_lease_retention_days, _delete_model_leases),
        ]
        configured = [(days, delete) for days, delete in targets if days is not None]
        if not configured:
            return MaintenanceJobResult(
                status=MaintenanceJobStatus.SKIPPED,
                message="cleanup_expired_runtime_records has no retention configured",
            )

        deleted_count = 0
        batch_limit_reached = False
        for retention_days, delete in configured:
            uow = self._uow_factory()
            async with uow:
                now = await uow.database_clock.get_now()
                target_count = await delete(uow, now - timedelta(days=retention_days), execution.batch_limit)
                await uow.commit()
            deleted_count += target_count
            batch_limit_reached = batch_limit_reached or target_count >= execution.batch_limit

        message = None
        if batch_limit_reached:
            message = "batch limit reached; more expired records may remain"

        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=deleted_count,
            message=message,
            summary=MaintenanceJobSummary(deleted_count=deleted_count),
        )
