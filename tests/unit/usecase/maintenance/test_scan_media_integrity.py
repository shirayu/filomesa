"""Unit tests for ScanMediaIntegrityUseCase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.services.media_storage import (
    BlobAttributes,
    MediaObjectInfo,
    MediaObjectPage,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.usecase.media.maintenance_scan import (
    ScanMediaIntegrityUseCase,
    ScanMediaIntegrityUseCaseRequest,
    _extract_user_id_from_key,
)
from tests.fakes.media_storage import MediaStorageTestDouble
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FakeStorage(MediaStorageTestDouble):
    def __init__(self, pages: list[tuple[MediaObjectInfo, ...]], next_cursors: list[str | None]) -> None:
        self._pages = pages
        self._next_cursors = next_cursors
        self.deleted_keys: list[str] = []
        self._call_index = 0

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


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


class TestScanMediaIntegrityUseCaseMissingStorage:
    """Missing Storage detection must not modify DB parts."""

    @pytest.mark.asyncio
    async def test_missing_storage_does_not_modify_db(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """A key referenced in DB but absent from S3 is logged; DB parts are unchanged."""
        storage = FakeStorage(pages=[()], next_cursors=[None])
        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=user_id))

        assert result.missing_storage_count == 0
        assert not storage.deleted_keys

    @pytest.mark.asyncio
    async def test_scan_detects_orphaned_storage(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """A key in S3 but absent from DB is classified as orphaned_storage."""
        orphaned_key = MediaObjectKey(f"media/{user_id}/asset-1/original.jpg")

        storage = FakeStorage(pages=[(_obj(orphaned_key),)], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=user_id))

        assert result.orphaned_storage_count == 1
        assert result.scanned_count >= 1
        assert not storage.deleted_keys

    @pytest.mark.asyncio
    async def test_scan_truncates_at_max_pages(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """scan_max_pages limits the number of listing pages; result is marked truncated."""
        key1 = MediaObjectKey(f"media/{user_id}/asset-1/original.jpg")
        key2 = MediaObjectKey(f"media/{user_id}/asset-2/original.jpg")

        storage = FakeStorage(
            pages=[(_obj(key1),), (_obj(key2),)],
            next_cursors=["cursor-1", None],
        )

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=user_id, scan_max_pages=1))

        assert result.pages_scanned == 1
        assert result.truncated is True
        assert result.message is not None
        assert "1" in result.message


class TestScanMediaIntegrityUseCaseEdgeCases:
    """Edge cases for _scan_page: unclassified keys, invalid UUIDs, multi-user path."""

    @pytest.mark.asyncio
    async def test_unclassified_key_without_media_prefix(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """Keys that don't start with media/<user_id>/ are silently skipped."""
        bad_key = MediaObjectKey("other/stuff/file.jpg")

        storage = FakeStorage(pages=[(_obj(bad_key),)], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=None))

        assert result.orphaned_storage_count == 0
        assert result.missing_storage_count == 0

    @pytest.mark.asyncio
    async def test_invalid_uuid_in_key_is_skipped(self, uow: StubUnitOfWork) -> None:
        """Keys with non-UUID user_id segment are silently skipped."""
        bad_key = MediaObjectKey("media/not-a-uuid/messages/abc/def/def.original.jpg")

        storage = FakeStorage(pages=[(_obj(bad_key),)], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=None))

        assert result.orphaned_storage_count == 0

    @pytest.mark.asyncio
    async def test_unclassifiable_key_with_valid_uuid_is_not_skipped_but_checked_against_db(
        self, user_id: uuid.UUID, uow: StubUnitOfWork
    ) -> None:
        """Keys with a valid UUID user segment are checked and found orphaned if not in DB."""
        key = MediaObjectKey(f"media/{user_id}/unknown-segment/file.jpg")

        storage = FakeStorage(pages=[(_obj(key),)], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=None))

        assert result.orphaned_storage_count == 1

    @pytest.mark.asyncio
    async def test_multi_user_scan_detects_orphans_across_users(self, uow: StubUnitOfWork) -> None:
        """When user_id=None, keys across different users are checked."""
        from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
        from filomesa.domain.value_objects.media_asset import (
            ImageProperties,
            MediaAssetState,
            MediaProcessingSource,
            MediaPurpose,
            MediaSource,
            MediaVariantKind,
        )

        user1 = uuid.uuid4()
        user2 = uuid.uuid4()
        key1 = MediaObjectKey(f"media/{user1}/asset-1/original.jpg")
        key2 = MediaObjectKey(f"media/{user2}/asset-2/original.jpg")

        # DB has key1
        asset = MediaAsset(
            owner_user_id=user1,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            created_at=datetime.now(UTC),
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.VISION,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=key1,
                    content_type="image/jpeg",
                    size_bytes=512,
                    image_properties=ImageProperties(width=10, height=10),
                )
            ],
        )
        await uow.media_asset_command.create(asset)

        storage = FakeStorage(pages=[(_obj(key1), _obj(key2))], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=None))

        assert result.orphaned_storage_count == 1
        assert result.scanned_count == 2

    @pytest.mark.asyncio
    async def test_empty_page_is_handled_gracefully(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """An empty page produces zero counts without errors."""
        storage = FakeStorage(pages=[()], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=user_id))

        assert result.scanned_count == 0
        assert result.pages_scanned == 1

    @pytest.mark.asyncio
    async def test_orphaned_storage_with_specific_user_id(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """When user_id is set, only keys matching the user are scanned."""
        orphaned_key = MediaObjectKey(f"media/{user_id}/asset-1/original.jpg")

        storage = FakeStorage(pages=[(_obj(orphaned_key),)], next_cursors=[None])

        usecase = ScanMediaIntegrityUseCase(storage, uow)
        result = await usecase.execute(ScanMediaIntegrityUseCaseRequest(user_id=user_id))

        assert result.orphaned_storage_count == 1

    @pytest.mark.asyncio
    async def test_scan_page_all_referenced_orphaned_count_zero(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """When all keys are in DB, orphaned_storage_count==0."""
        from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
        from filomesa.domain.value_objects.media_asset import (
            ImageProperties,
            MediaAssetState,
            MediaProcessingSource,
            MediaPurpose,
            MediaSource,
            MediaVariantKind,
        )

        key = MediaObjectKey(f"media/{user_id}/asset-1/original.jpg")
        asset = MediaAsset(
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="photo.jpg",
            created_at=datetime.now(UTC),
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.VISION,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=key,
                    content_type="image/jpeg",
                    size_bytes=512,
                    image_properties=ImageProperties(width=10, height=10),
                )
            ],
        )
        await uow.media_asset_command.create(asset)

        storage = FakeStorage(pages=[], next_cursors=[])
        usecase = ScanMediaIntegrityUseCase(storage, uow)

        page = MediaObjectPage(items=(_obj(key),), next_cursor=None)
        result = await usecase._scan_page(page, user_id)

        assert result["orphaned_storage"] == 0

    @pytest.mark.asyncio
    async def test_scan_page_skips_non_media_prefix_key_directly(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """_scan_page skips keys for which _extract_user_id_from_key returns None."""
        storage = FakeStorage(pages=[], next_cursors=[])
        usecase = ScanMediaIntegrityUseCase(storage, uow)

        page = MediaObjectPage(items=(_obj(MediaObjectKey("singlepart")),), next_cursor=None)
        result = await usecase._scan_page(page, user_id)

        assert result["orphaned_storage"] == 0
        assert result["pending"] == 0

    @pytest.mark.asyncio
    async def test_scan_page_skips_invalid_uuid_in_key_directly(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """_scan_page skips keys where the user_id segment is not a valid UUID."""
        storage = FakeStorage(pages=[], next_cursors=[])
        usecase = ScanMediaIntegrityUseCase(storage, uow)

        page = MediaObjectPage(
            items=(_obj(MediaObjectKey("media/not-a-uuid/messages/abc/def/def.original.jpg")),),
            next_cursor=None,
        )
        result = await usecase._scan_page(page, user_id)

        assert result["orphaned_storage"] == 0

    def test_extract_user_id_from_key_returns_none_for_non_media_prefix(self) -> None:
        """_extract_user_id_from_key returns None for keys that don't start with 'media/'."""
        assert _extract_user_id_from_key("other/user-id/file.jpg") is None
        assert _extract_user_id_from_key("singlepart") is None

    @pytest.mark.asyncio
    async def test_scan_page_skips_different_user_id(self, user_id: uuid.UUID, uow: StubUnitOfWork) -> None:
        """_scan_page skips keys belonging to other users when a specific user_id is provided."""
        storage = FakeStorage(pages=[], next_cursors=[])
        usecase = ScanMediaIntegrityUseCase(storage, uow)

        other_user_id = uuid.uuid4()
        other_key = MediaObjectKey(f"media/{other_user_id}/asset-1/original.jpg")

        page = MediaObjectPage(items=(_obj(other_key),), next_cursor=None)
        result = await usecase._scan_page(page, user_id)

        assert result["scanned"] == 1
        assert result["orphaned_storage"] == 0
        assert result["missing_storage"] == 0
