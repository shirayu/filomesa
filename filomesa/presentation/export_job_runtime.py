"""Presentation-composed startup and recovery wiring for export jobs."""

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.runtime_write_contract import RuntimeWriteIssuerId, RuntimeWriteOwnerProof
from filomesa.infrastructure.database.unit_of_work import RuntimeWriteUnitOfWorkIssuer
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    create_recovery_runtime_write_unit_of_work_factory,
)
from filomesa.presentation.export_job_runner import ExportJobRunner
from filomesa.usecase.export.cleanup_expired_archives import CleanupExpiredExportArchivesUseCase
from filomesa.usecase.export.export_job_state import ExportJobStateUseCase


async def initialize_export_jobs(app: FastAPI) -> None:
    """Initialize runner and perform mandatory stale-job recovery before serving."""
    db_manager = app.state.db_manager
    settings = app.state.settings

    def uow_factory():
        return RuntimeWriteUnitOfWorkIssuer(
            lambda: AsyncSession(db_manager.engine),
            settings.runtime_write.epoch_token,
            RuntimeWriteOwnerProof(issuer_id=RuntimeWriteIssuerId.BACKGROUND, identity="export-job-runner"),
        ).issue()

    app.state.export_job_runner = ExportJobRunner(
        uow_factory=uow_factory,
        storage=app.state.storage_service,
        settings=settings,
        heartbeat_interval_seconds=settings.maintenance.export_job_heartbeat_interval_seconds,
        shutdown_grace_seconds=settings.maintenance.shutdown_grace_seconds,
    )
    recovery_factory = create_recovery_runtime_write_unit_of_work_factory(app)
    await ExportJobStateUseCase(recovery_factory).reconcile_stale_jobs(
        settings.maintenance.export_job_stale_after_seconds
    )
    await CleanupExpiredExportArchivesUseCase(
        uow_factory=recovery_factory,
        storage=app.state.storage_service,
    ).recover_cancel_requested(settings.maintenance_execution.cleanup_expired_temporary_assets.batch_size)
