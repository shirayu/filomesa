"""Maintenance job registration for the application composition root."""

from collections.abc import Callable

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.infrastructure.database.unit_of_work import (
    RuntimeWriteUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
    SqlAlchemyUnitOfWork,
)
from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler
from filomesa.usecase.chat.load_model import LoadModelUseCase
from filomesa.usecase.export.cleanup_expired_archives import CleanupExpiredExportArchivesUseCase
from filomesa.usecase.maintenance import (
    CleanupExpiredExportArchivesJob,
    CleanupExpiredRuntimeRecordsJob,
    CleanupOldSessionsJob,
    ModelLeaseKeepAliveJob,
)
from filomesa.usecase.maintenance.media_jobs import (
    CleanupExpiredPendingMediaJob,
    CleanupExpiredTemporaryAssetsJob,
    CleanupOrphanedMediaJob,
    ScanMediaIntegrityJob,
)
from filomesa.usecase.maintenance.user_expiration import CleanupExpiredBrowserCheckUsersJob
from filomesa.usecase.media.maintenance import (
    CleanupExpiredPendingMediaUseCase,
    CleanupExpiredTemporaryAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCase,
    ScanMediaIntegrityUseCase,
)
from filomesa.usecase.user_expiration import CleanupExpiredBrowserCheckUsersUseCase


def register_maintenance_jobs(app: FastAPI, scheduler: object) -> None:
    """Register application maintenance jobs with the scheduler."""
    assert isinstance(scheduler, InProcessMaintenanceScheduler)
    generic_uow_factory = _create_uow_factory(app)
    runtime_write_uow_factory = _create_maintenance_runtime_write_uow_factory(app)
    browser_check_uow_factory = _create_browser_check_cleanup_runtime_write_uow_factory(app)
    _register_cleanup_old_sessions(app, scheduler, runtime_write_uow_factory)
    _register_media_jobs(app, scheduler, generic_uow_factory)
    _register_export_archive_cleanup(app, scheduler, generic_uow_factory)
    _register_model_lease_scheduler(app, scheduler, generic_uow_factory)
    _register_expired_browser_check_users(app, scheduler, browser_check_uow_factory)
    _register_expired_runtime_records(app, scheduler, generic_uow_factory)


def _register_expired_browser_check_users(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], RuntimeWriteUnitOfWork],
) -> None:
    settings = app.state.settings.maintenance.cleanup_expired_browser_check_users
    scheduler.register(
        CleanupExpiredBrowserCheckUsersJob(
            usecase_factory=lambda: CleanupExpiredBrowserCheckUsersUseCase(
                uow_factory=uow_factory, storage=app.state.storage_service
            ),
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=settings.enabled,
        interval_seconds=settings.interval_seconds,
        startup_delay_seconds=settings.startup_delay_seconds,
        timeout_seconds=settings.timeout_seconds,
    )


def _register_expired_runtime_records(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    settings = app.state.settings.maintenance.cleanup_expired_runtime_records
    scheduler.register(
        CleanupExpiredRuntimeRecordsJob(
            uow_factory=uow_factory,
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=settings.enabled,
        interval_seconds=settings.interval_seconds,
        startup_delay_seconds=settings.startup_delay_seconds,
        timeout_seconds=settings.timeout_seconds,
    )


def _register_cleanup_old_sessions(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], UnitOfWorkInterface],
) -> None:
    settings = app.state.settings.maintenance.cleanup_old_sessions
    scheduler.register(
        CleanupOldSessionsJob(
            uow_factory=uow_factory,
            storage=app.state.storage_service,
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=settings.enabled,
        interval_seconds=settings.interval_seconds,
        startup_delay_seconds=settings.startup_delay_seconds,
        timeout_seconds=settings.timeout_seconds,
    )


def _register_media_jobs(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    storage = app.state.storage_service
    maintenance = app.state.settings.maintenance

    pending_settings = maintenance.cleanup_expired_pending_media
    scheduler.register(
        CleanupExpiredPendingMediaJob(
            usecase=CleanupExpiredPendingMediaUseCase(storage=storage),
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=pending_settings.enabled,
        interval_seconds=pending_settings.interval_seconds,
        startup_delay_seconds=pending_settings.startup_delay_seconds,
        timeout_seconds=pending_settings.timeout_seconds,
    )

    scan_settings = maintenance.scan_media_integrity
    scheduler.register(
        ScanMediaIntegrityJob(
            usecase_factory=lambda: ScanMediaIntegrityUseCase(storage=storage, uow=uow_factory()),
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=scan_settings.enabled,
        interval_seconds=scan_settings.interval_seconds,
        startup_delay_seconds=scan_settings.startup_delay_seconds,
        timeout_seconds=scan_settings.timeout_seconds,
    )

    orphan_settings = maintenance.cleanup_orphaned_media
    scheduler.register(
        CleanupOrphanedMediaJob(
            usecase_factory=lambda: CleanupOrphanedMediaAssetsUseCase(uow=uow_factory(), storage=storage),
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=orphan_settings.enabled,
        interval_seconds=orphan_settings.interval_seconds,
        startup_delay_seconds=orphan_settings.startup_delay_seconds,
        timeout_seconds=orphan_settings.timeout_seconds,
    )

    temporary_settings = maintenance.cleanup_expired_temporary_assets
    scheduler.register(
        CleanupExpiredTemporaryAssetsJob(
            usecase_factory=lambda: CleanupExpiredTemporaryAssetsUseCase(uow=uow_factory(), storage=storage),
            execution_settings_factory=lambda: app.state.settings.maintenance_execution,
        ),
        enabled=temporary_settings.enabled,
        interval_seconds=temporary_settings.interval_seconds,
        startup_delay_seconds=temporary_settings.startup_delay_seconds,
        timeout_seconds=temporary_settings.timeout_seconds,
    )


def _register_model_lease_scheduler(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    settings = app.state.settings.maintenance.model_lease_scheduler
    scheduler.register(
        ModelLeaseKeepAliveJob(
            uow_factory=uow_factory,
            load_model_usecase=LoadModelUseCase(app.state.provider_registry),
        ),
        enabled=settings.enabled,
        interval_seconds=settings.interval_seconds,
        startup_delay_seconds=settings.startup_delay_seconds,
        timeout_seconds=settings.timeout_seconds,
    )


def _register_export_archive_cleanup(
    app: FastAPI,
    scheduler: InProcessMaintenanceScheduler,
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
) -> None:
    settings = app.state.settings.maintenance.cleanup_expired_temporary_assets
    execution = app.state.settings.maintenance_execution.cleanup_expired_temporary_assets
    scheduler.register(
        CleanupExpiredExportArchivesJob(
            usecase_factory=lambda: CleanupExpiredExportArchivesUseCase(
                uow_factory=uow_factory,
                storage=app.state.storage_service,
            ),
            batch_size=execution.batch_size,
        ),
        enabled=settings.enabled,
        interval_seconds=settings.interval_seconds,
        startup_delay_seconds=settings.startup_delay_seconds,
        timeout_seconds=settings.timeout_seconds,
    )


def _create_uow_factory(app: FastAPI) -> Callable[[], SqlAlchemyUnitOfWork]:
    db_manager = app.state.db_manager

    def uow_factory() -> SqlAlchemyUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_manager.engine)

        return SqlAlchemyUnitOfWork(session_factory)

    return uow_factory


def _create_maintenance_runtime_write_uow_factory(app: FastAPI) -> Callable[[], RuntimeWriteUnitOfWork]:
    """Create fresh epoch-bound transactions for stale-session deletion only."""
    db_manager = app.state.db_manager
    epoch_token = app.state.settings.runtime_write.epoch_token

    def uow_factory() -> RuntimeWriteUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_manager.engine)

        return RuntimeWriteUnitOfWorkIssuer(
            session_factory,
            epoch_token,
            RuntimeWriteOwnerProof(
                issuer_id=RuntimeWriteIssuerId.MAINTENANCE,
                identity="maintenance-cleanup-old-sessions",
            ),
        ).issue()

    return uow_factory


def _create_browser_check_cleanup_runtime_write_uow_factory(
    app: FastAPI,
) -> Callable[[], RuntimeWriteUnitOfWork]:
    """Create fresh runtime-write transactions owned by browser-check recovery."""
    db_manager = app.state.db_manager
    epoch_token = app.state.settings.runtime_write.epoch_token

    def uow_factory() -> RuntimeWriteUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_manager.engine)

        return RuntimeWriteUnitOfWorkIssuer(
            session_factory,
            epoch_token,
            RuntimeWriteOwnerProof(
                issuer_id=RuntimeWriteIssuerId.BROWSER_CHECK_CLEANUP,
                identity="maintenance-cleanup-expired-browser-check-users",
            ),
        ).issue()

    return uow_factory


MaintenanceJobRegistrar = Callable[[FastAPI, InProcessMaintenanceScheduler], None]
