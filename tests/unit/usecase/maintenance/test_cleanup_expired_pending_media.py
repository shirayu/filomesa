"""Unit tests for CleanupExpiredPendingMediaUseCase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.services.media_storage import (
    BlobAttributes,
    MediaObjectInfo,
    MediaObjectPage,
)
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder, UploadPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.usecase.media.maintenance_cleanup import (
    CleanupExpiredPendingMediaUseCase,
    CleanupExpiredPendingMediaUseCaseRequest,
)
from tests.fakes.media_storage import MediaStorageTestDouble


class FakeStorage(MediaStorageTestDouble):
    def __init__(self, pages: list[tuple[MediaObjectInfo, ...]], next_cursors: list[str | None]) -> None:
        self._pages = pages
        self._next_cursors = next_cursors
        self.deleted_keys: list[str] = []
        self._call_index = 0
        self.fail_on_delete: bool = False

    async def list_objects(
        self, prefix: MediaObjectPrefix | None = None, *, limit: int = 100, cursor: str | None = None
    ) -> MediaObjectPage:
        prefix_str = prefix.to_wire_value() if prefix is not None else ""
        if self._call_index >= len(self._pages):
            return MediaObjectPage(items=(), next_cursor=None)
        items = tuple(obj for obj in self._pages[self._call_index] if obj.key.startswith(prefix_str))
        next_cursor = self._next_cursors[self._call_index]
        self._call_index += 1
        return MediaObjectPage(items=items, next_cursor=next_cursor)

    async def delete(self, key: MediaObjectKey) -> None:
        if self.fail_on_delete:
            raise OSError("simulated delete failure")
        self.deleted_keys.append(key.to_wire_value())


def _obj(key: MediaObjectKey, last_modified: datetime | None = None) -> MediaObjectInfo:
    return MediaObjectInfo(
        key=key,
        size_bytes=512,
        last_modified=last_modified or datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
        content_type="image/jpeg",
        attributes=BlobAttributes(original_filename="test.jpg"),
    )


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


class TestCleanupExpiredPendingMediaUseCase:
    """Recent pending is excluded from expired pending cleanup."""

    @pytest.mark.asyncio
    async def test_skips_recent_pending(self, user_id: uuid.UUID) -> None:
        upload_id = uuid.uuid4()
        recent_key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, upload_id, "original", "jpg")
        recent_time = datetime.now(UTC) - timedelta(hours=1)

        storage = FakeStorage(pages=[(_obj(recent_key, recent_time),)], next_cursors=[None])

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=user_id, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 0
        assert result.expired_pending_count == 0
        assert not storage.deleted_keys

    @pytest.mark.asyncio
    async def test_deletes_expired_pending(self, user_id: uuid.UUID) -> None:
        upload_id = uuid.uuid4()
        expired_key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, upload_id, "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        storage = FakeStorage(pages=[(_obj(expired_key, old_time),)], next_cursors=[None])

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=user_id, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 1
        assert result.expired_pending_count == 1
        assert expired_key in storage.deleted_keys

    @pytest.mark.asyncio
    async def test_skips_non_pending_keys(self, user_id: uuid.UUID) -> None:
        old_key = MediaKeyBuilder.message(user_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        storage = FakeStorage(pages=[(_obj(old_key, old_time),)], next_cursors=[None])

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=user_id, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 0
        assert result.expired_pending_count == 0
        assert not storage.deleted_keys

    @pytest.mark.asyncio
    async def test_delete_error_increments_error_count(self, user_id: uuid.UUID) -> None:
        """A storage.delete() failure increments error_count without stopping the loop."""
        expired_key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        storage = FakeStorage(pages=[(_obj(expired_key, old_time),)], next_cursors=[None])
        storage.fail_on_delete = True

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=user_id, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 0
        assert result.error_count == 1
        assert result.expired_pending_count == 1

    @pytest.mark.asyncio
    async def test_multi_page_pagination(self, user_id: uuid.UUID) -> None:
        """All pages are processed when multiple pages exist."""
        key1 = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        key2 = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        storage = FakeStorage(
            pages=[(_obj(key1, old_time),), (_obj(key2, old_time),)],
            next_cursors=["cursor-1", None],
        )

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=user_id, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 2
        assert result.expired_pending_count == 2
        assert result.pages_processed == 2

    @pytest.mark.asyncio
    async def test_system_scope_when_user_id_none(self, user_id: uuid.UUID) -> None:
        """When user_id is None, all users' expired pending objects are deleted."""
        expired_key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        storage = FakeStorage(pages=[(_obj(expired_key, old_time),)], next_cursors=[None])

        usecase = CleanupExpiredPendingMediaUseCase(storage)
        result = await usecase.execute(
            CleanupExpiredPendingMediaUseCaseRequest(user_id=None, pending_retention_seconds=24 * 3600)
        )

        assert result.deleted_count == 1
        assert result.expired_pending_count == 1
        assert expired_key in storage.deleted_keys

    def test_is_expired_pending_user_mismatch_returns_false(self, user_id: uuid.UUID) -> None:
        """_is_expired_pending returns False when the key belongs to a different user."""
        from filomesa.usecase.media.maintenance_cleanup import _is_expired_pending

        other_user = uuid.uuid4()
        key = MediaKeyBuilder.pending(other_user, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        old_time = datetime.now(UTC) - timedelta(hours=25)

        assert _is_expired_pending(_obj(key, old_time), user_id, datetime.now(UTC)) is False

    def test_is_expired_pending_naive_datetime_is_treated_as_utc(self, user_id: uuid.UUID) -> None:
        """Timezone-naive last_modified is coerced to UTC before comparison."""
        from filomesa.usecase.media.maintenance_cleanup import _is_expired_pending

        key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg")
        naive_old = datetime(2020, 1, 1, 0, 0)

        obj = MediaObjectInfo(
            key=key,
            size_bytes=512,
            last_modified=naive_old,
            content_type="image/jpeg",
            attributes=BlobAttributes(original_filename="test.jpg"),
        )
        assert _is_expired_pending(obj, user_id, datetime.now(UTC)) is True
