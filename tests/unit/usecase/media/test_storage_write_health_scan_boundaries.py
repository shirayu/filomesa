"""Characterize how a leftover storage write-health probe appears to media scans."""

from datetime import UTC, datetime

import pytest

from filomesa.domain.services.media_storage import BlobAttributes, MediaObjectInfo, MediaObjectPage
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.admin_media_orphan_helpers import is_orphan_candidate
from filomesa.usecase.media.maintenance_cleanup import _is_expired_pending
from filomesa.usecase.media.maintenance_scan import ScanMediaIntegrityUseCase
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork

PROBE_KEY = "media/_health/write-probe/00000000-0000-4000-8000-000000000001.txt"


def _probe_object() -> MediaObjectInfo:
    return MediaObjectInfo(
        key=MediaObjectKey(PROBE_KEY),
        size_bytes=1,
        last_modified=datetime(2020, 1, 1, tzinfo=UTC),
        content_type="text/plain",
        attributes=BlobAttributes(),
    )


def test_leftover_probe_is_not_an_admin_orphan_candidate() -> None:
    assert is_orphan_candidate(_probe_object(), datetime(2021, 1, 1, tzinfo=UTC)) is False


@pytest.mark.asyncio
async def test_leftover_probe_is_not_integrity_scan_media_state() -> None:
    uow = StubUnitOfWork()
    usecase = ScanMediaIntegrityUseCase(FakeMediaStorage(), uow)

    result = await usecase._scan_page(MediaObjectPage(items=(_probe_object(),), next_cursor=None), user_id=None)

    assert result == {"scanned": 1, "missing_storage": 0, "orphaned_storage": 0, "pending": 0}


def test_leftover_probe_is_not_expired_pending_media() -> None:
    assert _is_expired_pending(_probe_object(), user_id=None, cutoff=datetime(2021, 1, 1, tzinfo=UTC)) is False
