"""HTTP handler behavior for export-job lifecycle failures and success paths."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Response

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode, MediaErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.export_job import ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.presentation.api.export_jobs import (
    cancel_export_job,
    create_export_job,
    delete_export_job,
    download_export_job,
    get_export_job_status,
)
from tests.settings_factory import make_test_settings


def _user() -> User:
    return User(id=uuid.uuid4(), username="export-test-user")


def _job(
    user: User,
    *,
    status: ExportJobStatus = ExportJobStatus.PENDING,
    storage_key: MediaObjectKey | None = None,
) -> ExportJobRecord:
    assert user.id is not None
    return ExportJobRecord(
        id=uuid.uuid4(),
        user_id=user.id,
        status=status,
        created_at=datetime.now(UTC),
        storage_key=storage_key,
        retention_seconds=3600,
        archive_size_limit_bytes=1024,
    )


@pytest.mark.asyncio
async def test_create_export_job_dispatch_failure_settles_job() -> None:
    user = _user()
    created = _job(user)
    usecase = AsyncMock()
    usecase.execute.return_value = created
    runner = MagicMock()
    runner.submit_export.side_effect = AppException(ServerErrorCode.INTERNAL_ERROR, "runner stopping")

    with pytest.raises(AppException) as error:
        await create_export_job(user, usecase, runner)

    assert error.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert error.value.message == "Export job could not be dispatched"
    usecase.fail_dispatch.assert_awaited_once_with(created.id)


@pytest.mark.asyncio
async def test_get_export_job_status_returns_not_found_for_unowned_or_missing_job() -> None:
    user = _user()
    usecase = AsyncMock()
    usecase.get_status.return_value = None

    with pytest.raises(AppException) as error:
        await get_export_job_status(uuid.uuid4(), user, usecase, make_test_settings())

    assert error.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_cancel_and_delete_handlers_map_missing_results_to_not_found() -> None:
    user = _user()
    cancel_usecase = AsyncMock()
    cancel_usecase.execute.return_value = None
    with pytest.raises(AppException) as cancel_error:
        await cancel_export_job(uuid.uuid4(), user, cancel_usecase)
    assert cancel_error.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    for result in (None, False):
        delete_usecase = AsyncMock()
        delete_usecase.execute.return_value = result
        with pytest.raises(AppException) as delete_error:
            await delete_export_job(uuid.uuid4(), user, delete_usecase)
        assert delete_error.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_download_rejects_incomplete_jobs_and_maps_storage_errors() -> None:
    user = _user()
    usecase = AsyncMock()
    storage = AsyncMock()
    pending = _job(user)
    usecase.get_download.return_value = pending
    with pytest.raises(AppException) as pending_error:
        await download_export_job(pending.id, user, usecase, storage)
    assert pending_error.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

    completed_without_key = _job(user, status=ExportJobStatus.DONE)
    usecase.get_download.return_value = completed_without_key
    with pytest.raises(AppException) as missing_key_error:
        await download_export_job(completed_without_key.id, user, usecase, storage)
    assert missing_key_error.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

    completed = _job(
        user,
        status=ExportJobStatus.DONE,
        storage_key=MediaObjectKey.parse("exports/archive.zip"),
    )
    usecase.get_download.return_value = completed
    storage.get.side_effect = AppException(MediaErrorCode.STORAGE_ERROR, "storage unavailable")
    with pytest.raises(AppException) as storage_error:
        await download_export_job(completed.id, user, usecase, storage)
    assert storage_error.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert storage_error.value.__cause__ is storage.get.side_effect


@pytest.mark.asyncio
async def test_cancel_acceptance_and_download_success_return_http_responses() -> None:
    user = _user()
    job = _job(user)
    cancel_usecase = AsyncMock()
    cancel_usecase.execute.return_value = (job, True)
    accepted = await cancel_export_job(job.id, user, cancel_usecase)
    assert isinstance(accepted, Response)
    assert accepted.status_code == 202

    completed = _job(
        user,
        status=ExportJobStatus.DONE,
        storage_key=MediaObjectKey.parse("exports/archive.zip"),
    )
    get_usecase = AsyncMock()
    get_usecase.get_download.return_value = completed
    storage = AsyncMock()
    storage.get.return_value = b"archive-bytes"
    downloaded = await download_export_job(completed.id, user, get_usecase, storage)
    assert downloaded.status_code == 200
    assert downloaded.body == b"archive-bytes"
    storage.get.assert_awaited_once_with(completed.storage_key)
