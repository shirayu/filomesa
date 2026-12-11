"""Default export-job settings and dispatch failure settlement."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.repositories.export_job_repository import ExportJobCreatorRepositoryInterface
from filomesa.domain.repositories.system_config_repository import SystemConfigRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.export.create_export_job import CreateExportJobUseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [None])
async def test_create_job_uses_default_limits_when_config_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    config: SystemConfig | None,
) -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    job_id = uuid.uuid4()
    created = ExportJobRecord(
        id=job_id,
        user_id=user_id,
        status=ExportJobStatus.PENDING,
        created_at=datetime.now(UTC),
        retention_seconds=86400,
        archive_size_limit_bytes=2_147_483_648,
    )
    create_job = AsyncMock(spec=ExportJobCreatorRepositoryInterface, return_value=created)
    commit = AsyncMock(spec=UnitOfWorkInterface)
    monkeypatch.setattr(
        uow.system_config,
        "get",
        AsyncMock(spec=SystemConfigRepositoryInterface, return_value=config),
    )
    monkeypatch.setattr(uow.export_job_creator, "create_job", create_job)
    monkeypatch.setattr(uow, "commit", commit)

    result = await CreateExportJobUseCase(uow).execute(user_id=user_id, job_id=job_id)

    assert result == created
    create_job.assert_awaited_once()
    assert create_job.await_args is not None
    new_job = create_job.await_args.args[0]
    assert new_job.id == job_id
    assert new_job.user_id == user_id
    assert new_job.retention_seconds == 86400
    assert new_job.archive_size_limit_bytes == 2_147_483_648
    commit.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_fail_dispatch_marks_pending_job_processing_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    job_id = uuid.uuid4()
    fail_pending_job = AsyncMock(spec=ExportJobCreatorRepositoryInterface, return_value=True)
    commit = AsyncMock(spec=UnitOfWorkInterface)
    monkeypatch.setattr(uow.export_job_creator, "fail_pending_job", fail_pending_job)
    monkeypatch.setattr(uow, "commit", commit)

    await CreateExportJobUseCase(uow).fail_dispatch(job_id)

    fail_pending_job.assert_awaited_once_with(job_id, ExportJobOutcomeCode.PROCESSING_FAILED)
    commit.assert_awaited_once_with()
