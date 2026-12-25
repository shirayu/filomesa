"""Tests for presentation maintenance job registration."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.infrastructure.config.maintenance import (
    CleanupExpiredBrowserCheckUsersJobSettings,
    CleanupOldSessionsJobSettings,
    MaintenanceSettings,
    ModelLeaseSchedulerJobSettings,
)
from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteCommandId,
    RuntimeWriteIssuerId,
)
from filomesa.infrastructure.database.unit_of_work import RuntimeWriteUnitOfWork, SqlAlchemyUnitOfWork
from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler
from filomesa.infrastructure.server.maintenance_lifecycle import start_maintenance_scheduler
from filomesa.presentation.maintenance_jobs import _create_uow_factory, register_maintenance_jobs
from filomesa.usecase.maintenance import (
    CleanupExpiredBrowserCheckUsersJob,
    CleanupExpiredExportArchivesJob,
    CleanupExpiredPendingMediaJob,
    CleanupExpiredRuntimeRecordsJob,
    CleanupExpiredTemporaryAssetsJob,
    CleanupOldSessionsJob,
    CleanupOrphanedMediaJob,
    ModelLeaseKeepAliveJob,
    ScanMediaIntegrityJob,
)
from tests.settings_factory import make_test_settings

_EXPECTED_JOB_COUNT = 9


def _make_app(maintenance: MaintenanceSettings | None = None) -> FastAPI:
    app = FastAPI()
    test_settings = make_test_settings()
    app.state.settings = SimpleNamespace(
        maintenance=maintenance or test_settings.maintenance,
        maintenance_execution=test_settings.maintenance_execution,
        runtime_write=test_settings.runtime_write,
    )
    app.state.db_manager = SimpleNamespace(engine=object())
    app.state.storage_service = object()
    app.state.provider_registry = object()
    return app


def _registered_jobs(scheduler: MagicMock) -> dict[type, dict[str, Any]]:
    """Return {job_type: kwargs} for all register() calls."""
    result: dict[type, dict[str, Any]] = {}
    for c in scheduler.register.call_args_list:
        job = c.args[0]
        result[type(job)] = dict(c.kwargs)
    return result


def test_register_maintenance_jobs_registers_cleanup_old_sessions() -> None:
    """The registrar wires CleanupOldSessionsJob with configured scheduler settings."""
    default_maintenance = make_test_settings().maintenance
    app = _make_app(
        default_maintenance.model_copy(
            update={
                "cleanup_old_sessions": CleanupOldSessionsJobSettings(
                    enabled=True,
                    interval_seconds=120,
                    startup_delay_seconds=5,
                    timeout_seconds=30,
                    batch_limit=7,
                    retention_days=90,
                )
            }
        )
    )
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    assert scheduler.register.call_count == _EXPECTED_JOB_COUNT
    jobs = _registered_jobs(scheduler)
    assert jobs[CleanupExpiredRuntimeRecordsJob] == {
        "enabled": False,
        "interval_seconds": 3600,
        "startup_delay_seconds": 240,
        "timeout_seconds": 300,
    }
    assert CleanupOldSessionsJob in jobs
    assert jobs[CleanupOldSessionsJob] == {
        "enabled": True,
        "interval_seconds": 120,
        "startup_delay_seconds": 5,
        "timeout_seconds": 30,
    }


def test_register_maintenance_jobs_keeps_cleanup_old_sessions_disabled_by_default() -> None:
    """CleanupOldSessionsJob is registered but not scheduled to run by default."""
    app = _make_app()
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    assert scheduler.register.call_count == _EXPECTED_JOB_COUNT
    jobs = _registered_jobs(scheduler)
    assert CleanupOldSessionsJob in jobs
    assert jobs[CleanupOldSessionsJob] == {
        "enabled": False,
        "interval_seconds": 3600,
        "startup_delay_seconds": 60,
        "timeout_seconds": 300,
    }


@pytest.mark.parametrize(
    ("global_enabled", "job_enabled", "expected_registration"),
    [
        (False, False, False),
        (False, True, False),
        (True, False, True),
        (True, True, True),
    ],
)
def test_maintenance_global_and_expiration_job_enabled_matrix(
    global_enabled: bool,
    job_enabled: bool,
    expected_registration: bool,
) -> None:
    """Global maintenance and the expiration job switch independently gate execution."""
    default_maintenance = make_test_settings().maintenance
    app = _make_app(
        default_maintenance.model_copy(
            update={
                "enabled": global_enabled,
                "cleanup_expired_browser_check_users": CleanupExpiredBrowserCheckUsersJobSettings(
                    enabled=job_enabled,
                    interval_seconds=60,
                    startup_delay_seconds=0,
                    timeout_seconds=30,
                    batch_size=1,
                ),
            }
        )
    )
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)
    app.state.maintenance_scheduler = scheduler
    app.state.maintenance_job_registrar = register_maintenance_jobs

    start_maintenance_scheduler(app)

    if not expected_registration:
        scheduler.register.assert_not_called()
        scheduler.start.assert_not_called()
        return

    jobs = _registered_jobs(scheduler)
    assert CleanupExpiredBrowserCheckUsersJob in jobs
    assert jobs[CleanupExpiredBrowserCheckUsersJob]["enabled"] is job_enabled
    scheduler.start.assert_called_once_with()


def test_register_maintenance_jobs_registers_all_media_jobs() -> None:
    """All media maintenance jobs are registered with default settings."""
    app = _make_app()
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    jobs = _registered_jobs(scheduler)
    assert CleanupExpiredPendingMediaJob in jobs
    assert ScanMediaIntegrityJob in jobs
    assert CleanupOrphanedMediaJob in jobs
    assert CleanupExpiredTemporaryAssetsJob in jobs

    pending = jobs[CleanupExpiredPendingMediaJob]
    assert pending["enabled"] is True
    assert pending["interval_seconds"] == 4 * 3600
    assert pending["startup_delay_seconds"] == 2 * 60

    scan = jobs[ScanMediaIntegrityJob]
    assert scan["enabled"] is True
    assert scan["interval_seconds"] == 24 * 3600
    assert scan["startup_delay_seconds"] == 5 * 60

    orphan = jobs[CleanupOrphanedMediaJob]
    assert orphan["enabled"] is True
    assert orphan["interval_seconds"] == 10 * 60
    assert orphan["startup_delay_seconds"] == 10 * 60

    temporary = jobs[CleanupExpiredTemporaryAssetsJob]
    assert temporary["enabled"] is True
    assert temporary["interval_seconds"] == 4 * 3600
    assert temporary["startup_delay_seconds"] == 3 * 60


def test_register_maintenance_jobs_registers_export_archive_cleanup() -> None:
    """The export archive cleanup uses the existing scheduled cleanup execution window."""
    app = _make_app()
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    jobs = _registered_jobs(scheduler)
    assert CleanupExpiredExportArchivesJob in jobs
    assert jobs[CleanupExpiredExportArchivesJob] == {
        "enabled": True,
        "interval_seconds": 4 * 3600,
        "startup_delay_seconds": 3 * 60,
        "timeout_seconds": 10 * 60,
    }


def test_register_maintenance_jobs_registers_model_lease_scheduler() -> None:
    """The registrar wires ModelLeaseKeepAliveJob with configured scheduler settings and the provider registry."""
    default_maintenance = make_test_settings().maintenance
    app = _make_app(
        default_maintenance.model_copy(
            update={
                "model_lease_scheduler": ModelLeaseSchedulerJobSettings(
                    enabled=True,
                    interval_seconds=30,
                    startup_delay_seconds=30,
                    timeout_seconds=30,
                )
            }
        )
    )
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    jobs = _registered_jobs(scheduler)
    job = next(
        call.args[0] for call in scheduler.register.call_args_list if isinstance(call.args[0], ModelLeaseKeepAliveJob)
    )
    assert ModelLeaseKeepAliveJob in jobs
    assert job.name == "model_lease_keep_alive"
    assert jobs[ModelLeaseKeepAliveJob] == {
        "enabled": True,
        "interval_seconds": 30,
        "startup_delay_seconds": 30,
        "timeout_seconds": 30,
    }


def test_create_uow_factory_uses_app_engine_and_returns_a_new_uow_per_call() -> None:
    """The maintenance composition root creates isolated UoW instances per invocation."""
    app = FastAPI()
    engine = object()
    app.state.db_manager = SimpleNamespace(engine=engine)

    with patch("filomesa.presentation.maintenance_jobs.AsyncSession") as async_session:
        uow_factory = _create_uow_factory(app)
        first_uow = uow_factory()
        second_uow = uow_factory()
        first_session = first_uow._session_factory()

    async_session.assert_called_once_with(engine)
    assert first_uow is not second_uow
    assert first_session is async_session.return_value


def test_maintenance_capability_is_limited_to_old_session_cleanup() -> None:
    app = _make_app()
    scheduler = MagicMock(spec=InProcessMaintenanceScheduler)

    register_maintenance_jobs(app, scheduler)

    cleanup_job = next(
        call.args[0] for call in scheduler.register.call_args_list if isinstance(call.args[0], CleanupOldSessionsJob)
    )
    model_lease_job = next(
        call.args[0] for call in scheduler.register.call_args_list if isinstance(call.args[0], ModelLeaseKeepAliveJob)
    )
    scan_job = next(
        call.args[0] for call in scheduler.register.call_args_list if isinstance(call.args[0], ScanMediaIntegrityJob)
    )
    orphan_job = next(
        call.args[0] for call in scheduler.register.call_args_list if isinstance(call.args[0], CleanupOrphanedMediaJob)
    )
    temporary_job = next(
        call.args[0]
        for call in scheduler.register.call_args_list
        if isinstance(call.args[0], CleanupExpiredTemporaryAssetsJob)
    )
    pending_job = next(
        call.args[0]
        for call in scheduler.register.call_args_list
        if isinstance(call.args[0], CleanupExpiredPendingMediaJob)
    )

    cleanup_uow = cleanup_job._uow_factory()
    model_lease_uow = model_lease_job._uow_factory()

    assert isinstance(cleanup_uow, RuntimeWriteUnitOfWork)
    assert cleanup_uow.issuer_id is RuntimeWriteIssuerId.MAINTENANCE
    assert cleanup_uow.command_registration.command_id is RuntimeWriteCommandId.MAINTENANCE_CLEANUP_OLD_SESSIONS
    assert cleanup_uow.owner_proof.identity == "maintenance-cleanup-old-sessions"
    assert isinstance(model_lease_uow, SqlAlchemyUnitOfWork)
    assert not isinstance(model_lease_uow, RuntimeWriteUnitOfWork)
    assert isinstance(scan_job._usecase_factory()._uow, SqlAlchemyUnitOfWork)
    assert isinstance(orphan_job._usecase_factory()._uow, SqlAlchemyUnitOfWork)
    assert isinstance(temporary_job._usecase_factory()._uow, SqlAlchemyUnitOfWork)
    assert not hasattr(pending_job._usecase, "_uow")
