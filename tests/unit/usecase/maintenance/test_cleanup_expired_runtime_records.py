"""Tests for CleanupExpiredRuntimeRecordsJob."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from filomesa.domain.repositories.auth_session_device_info_repository import AuthSessionDeviceInfoRepositoryInterface
from filomesa.domain.repositories.model_lease_repository import ModelLeaseCleanupRepositoryInterface
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobStatus
from filomesa.domain.value_objects.maintenance_settings import (
    CleanupExpiredRuntimeRecordsExecutionSettings,
    MaintenanceExecutionSettings,
)
from filomesa.usecase.maintenance.cleanup_expired_runtime_records import CleanupExpiredRuntimeRecordsJob
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_DATABASE_NOW = datetime(2026, 6, 26, tzinfo=UTC)


def _context() -> MaintenanceJobContext:
    return MaintenanceJobContext(started_at=datetime(2030, 1, 1, tzinfo=UTC), maintenance_run_token="test-run")


def _uow(*, deleted: int = 0) -> tuple[StubUnitOfWork, AsyncMock]:
    uow = StubUnitOfWork()
    uow.freeze_database_clock(_DATABASE_NOW)
    repository = AsyncMock(spec=AuthSessionDeviceInfoRepositoryInterface)
    delete_orphaned = repository.delete_orphaned
    delete_orphaned.return_value = deleted
    uow.auth_session_device_info.delete_orphaned = delete_orphaned
    return uow, delete_orphaned


def _job(uow: StubUnitOfWork, *, device_info_retention_days: int | None, batch_limit: int = 500):
    return CleanupExpiredRuntimeRecordsJob(
        uow_factory=lambda: uow,
        execution_settings_factory=lambda: MaintenanceExecutionSettings(
            cleanup_expired_runtime_records=CleanupExpiredRuntimeRecordsExecutionSettings(
                batch_limit=batch_limit,
                device_info_retention_days=device_info_retention_days,
            )
        ),
    )


def test_job_name_is_stable() -> None:
    assert _job(_uow()[0], device_info_retention_days=None).name == "cleanup_expired_runtime_records"


@pytest.mark.asyncio
async def test_unset_retention_deletes_nothing() -> None:
    uow, delete_orphaned = _uow()

    result = await _job(uow, device_info_retention_days=None).run(_context())

    assert result.status == MaintenanceJobStatus.SKIPPED
    delete_orphaned.assert_not_awaited()
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_configured_retention_deletes_from_the_database_clock_and_commits() -> None:
    uow, delete_orphaned = _uow(deleted=3)

    result = await _job(uow, device_info_retention_days=7, batch_limit=10).run(_context())

    delete_orphaned.assert_awaited_once_with(created_before=_DATABASE_NOW - timedelta(days=7), limit=10)
    uow.assert_committed()
    assert result.status == MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 3
    assert result.summary is not None
    assert result.summary.deleted_count == 3
    assert result.message is None


@pytest.mark.asyncio
async def test_full_batch_reports_that_more_records_may_remain() -> None:
    result = await _job(_uow(deleted=2)[0], device_info_retention_days=1, batch_limit=2).run(_context())

    assert result.message == "batch limit reached; more expired records may remain"


@pytest.mark.asyncio
async def test_each_configured_target_uses_its_own_retention_and_transaction() -> None:
    uow, delete_orphaned = _uow(deleted=3)
    leases = AsyncMock(spec=ModelLeaseCleanupRepositoryInterface)
    leases.delete_expired.return_value = 4

    with patch.object(StubUnitOfWork, "model_lease_cleanup", leases):
        result = await CleanupExpiredRuntimeRecordsJob(
            uow_factory=lambda: uow,
            execution_settings_factory=lambda: MaintenanceExecutionSettings(
                cleanup_expired_runtime_records=CleanupExpiredRuntimeRecordsExecutionSettings(
                    device_info_retention_days=7, model_lease_retention_days=2
                )
            ),
        ).run(_context())

    delete_orphaned.assert_awaited_once_with(created_before=_DATABASE_NOW - timedelta(days=7), limit=500)
    leases.delete_expired.assert_awaited_once_with(expired_before=_DATABASE_NOW - timedelta(days=2), limit=500)
    assert result.processed_count == 7
