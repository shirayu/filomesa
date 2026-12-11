"""Tests for admin media scan run use case helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunUpdate
from filomesa.usecase.media.admin_media_models import (
    AdminMediaDeleteOrphansRequest,
    AdminMediaScanRunStatus,
)
from filomesa.usecase.media.admin_media_scan_runs import _complete_scan_run
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def test_admin_media_delete_orphans_request_rejects_selection_over_batch_limit() -> None:
    with pytest.raises(AppException) as exc_info:
        AdminMediaDeleteOrphansRequest(
            actor_user_id=uuid.uuid4(),
            batch_limit=1,
            orphan_candidate_ids=("orphan-a", "orphan-b"),
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_complete_scan_run_raises_not_found_when_record_disappears() -> None:
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await _complete_scan_run(
            uow,
            uuid.uuid4(),
            AdminMediaScanRunUpdate(
                status=AdminMediaScanRunStatus.COMPLETED,
                completed_at=datetime.now(UTC),
            ),
        )

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
