"""Unit tests for admin media use cases."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import (
    BlobAttributes,
    MediaObjectInfo,
    MediaObjectPage,
)
from filomesa.domain.value_objects.media_asset import (
    ImageProperties as AssetImageProperties,
)
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.media.admin_media_models import (
    MAX_ADMIN_MEDIA_OPERATION_ITEMS,
    AdminMediaAssetOperationRequest,
    AdminMediaCreateScanRunRequest,
    AdminMediaDeleteOrphansRequest,
    AdminMediaItemResultStatus,
    AdminMediaOrphanListRequest,
    AdminMediaScanRunStatus,
)
from tests.fakes.media_storage import MediaStorageTestDouble
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FakeStorage(MediaStorageTestDouble):
    def __init__(
        self,
        pages: list[tuple[MediaObjectInfo, ...]],
        *,
        next_cursors: list[str | None] | None = None,
        list_objects_error: Exception | None = None,
        delete_error: Exception | None = None,
    ) -> None:
        self._pages = pages
        self._next_cursors = next_cursors or [None] * len(pages)
        self._call_index = 0
        self._list_objects_error = list_objects_error
        self._delete_error = delete_error
        self.deleted_keys: list[MediaObjectKey] = []
        self.deleted_prefixes: list[MediaObjectPrefix] = []

    async def list_objects(
        self,
        prefix: MediaObjectPrefix | None = None,
        *,
        limit: int = 100,
        cursor: str | None = None,
    ) -> MediaObjectPage:
        _ = limit
        if self._list_objects_error is not None:
            raise self._list_objects_error
        if cursor is None:
            page_index = self._call_index
            self._call_index += 1
        else:
            page_index = int(cursor.removeprefix("page:"))
        if page_index >= len(self._pages):
            return MediaObjectPage(items=(), next_cursor=None)
        prefix_value = prefix.to_wire_value() if prefix is not None else ""
        items = tuple(item for item in self._pages[page_index] if item.key.to_wire_value().startswith(prefix_value))
        return MediaObjectPage(items=items, next_cursor=self._next_cursors[page_index])

    async def delete(self, key: MediaObjectKey) -> None:
        if self._delete_error is not None:
            raise self._delete_error
        self.deleted_keys.append(key)

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        if self._delete_error is not None:
            raise self._delete_error
        self.deleted_prefixes.append(prefix)


@pytest.mark.asyncio
async def test_delete_assets_protects_in_use_asset() -> None:
    actor_id = uuid.uuid4()
    asset = _asset(owner_user_id=uuid.uuid4(), state=MediaAssetState.PERSISTENT)
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    await media_repo.create(asset)
    media_repo.referenced_asset_ids.add(asset.id)
    storage = FakeStorage(pages=[])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.delete_assets(
        AdminMediaAssetOperationRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="remove unused media",
            media_asset_ids=(asset.id,),
        )
    )

    assert result.deleted_count == 0
    assert result.failed_count == 0
    assert result.items[0].status == AdminMediaItemResultStatus.PROTECTED
    assert asset.id in media_repo.assets
    assert not storage.deleted_keys


@pytest.mark.asyncio
async def test_delete_assets_dry_run_resolves_selected_asset_outside_first_list_page() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    base_time = datetime.now(UTC)
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    selected_asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    selected_asset.created_at = base_time - timedelta(days=2)
    await media_repo.create(selected_asset)
    for index in range(100):
        asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
        asset.created_at = base_time + timedelta(seconds=index)
        await media_repo.create(asset)
    storage = FakeStorage(pages=[])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.delete_assets(
        AdminMediaAssetOperationRequest(
            actor_user_id=actor_id,
            dry_run=True,
            media_asset_ids=(selected_asset.id,),
        )
    )

    assert result.items[0].status == AdminMediaItemResultStatus.WOULD_DELETE
    assert result.matched_count == 1
    assert result.total_size_bytes == 512
    assert selected_asset.id in media_repo.assets
    assert not storage.deleted_keys


@pytest.mark.asyncio
async def test_delete_orphans_uses_candidate_id_without_public_storage_key() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    orphan_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    obj = MediaObjectInfo(
        key=orphan_key,
        size_bytes=512,
        last_modified=datetime.now(UTC) - timedelta(days=2),
        content_type="image/jpeg",
        attributes=BlobAttributes(original_filename="orphan.jpg"),
    )
    uow = StubUnitOfWork()
    storage = FakeStorage(pages=[(obj,), (obj,)])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    listed = await usecase.list_orphans(AdminMediaOrphanListRequest(older_than_seconds=24 * 3600))
    candidate = listed.items[0]

    assert candidate.storage_key.storage_key_digest
    assert "storage_key" not in candidate.model_dump()["storage_key"]

    result = await usecase.delete_orphans(
        AdminMediaDeleteOrphansRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="cleanup orphan",
            orphan_candidate_ids=(candidate.orphan_candidate_id,),
            older_than_seconds=24 * 3600,
        )
    )

    assert result.deleted_count == 1
    assert result.items[0].status == AdminMediaItemResultStatus.DELETED
    assert storage.deleted_keys == [orphan_key]


@pytest.mark.asyncio
async def test_delete_orphans_uses_request_cursor_to_resolve_selected_candidate() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    first_page_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    selected_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    first_page_obj = _storage_object(first_page_key)
    selected_obj = _storage_object(selected_key)
    uow = StubUnitOfWork()
    storage = FakeStorage(
        pages=[(first_page_obj,), (selected_obj,)],
        next_cursors=["page:1", None],
    )
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    first_page = await usecase.list_orphans(AdminMediaOrphanListRequest(limit=1, older_than_seconds=24 * 3600))
    selected_page = await usecase.list_orphans(
        AdminMediaOrphanListRequest(cursor=first_page.next_cursor, limit=1, older_than_seconds=24 * 3600)
    )
    selected = selected_page.items[0]

    result = await usecase.delete_orphans(
        AdminMediaDeleteOrphansRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="cleanup selected orphan",
            orphan_candidate_ids=(selected.orphan_candidate_id,),
            older_than_seconds=24 * 3600,
            cursor=first_page.next_cursor,
            scan_max_pages=1,
        )
    )

    assert result.matched_count == 1
    assert result.items[0].orphan_candidate_id == selected.orphan_candidate_id
    assert result.items[0].status == AdminMediaItemResultStatus.DELETED
    assert storage.deleted_keys == [selected_key]


@pytest.mark.asyncio
async def test_delete_orphans_returns_failed_item_when_selected_candidate_is_outside_scan_window() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    first_page_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    selected_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    first_page_obj = _storage_object(first_page_key)
    selected_obj = _storage_object(selected_key)
    uow = StubUnitOfWork()
    storage = FakeStorage(
        pages=[(first_page_obj,), (selected_obj,)],
        next_cursors=["page:1", None],
    )
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    selected_page = await usecase.list_orphans(
        AdminMediaOrphanListRequest(cursor="page:1", limit=1, older_than_seconds=24 * 3600)
    )
    selected = selected_page.items[0]

    result = await usecase.delete_orphans(
        AdminMediaDeleteOrphansRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="cleanup selected orphan",
            orphan_candidate_ids=(selected.orphan_candidate_id,),
            older_than_seconds=24 * 3600,
            scan_max_pages=1,
        )
    )

    assert result.matched_count == 1
    assert result.failed_count == 1
    assert result.items[0].orphan_candidate_id == selected.orphan_candidate_id
    assert result.items[0].status == AdminMediaItemResultStatus.FAILED
    assert storage.deleted_keys == []


def test_asset_operation_request_rejects_selection_larger_than_batch_limit() -> None:
    with pytest.raises(AppException):
        AdminMediaAssetOperationRequest(
            actor_user_id=uuid.uuid4(),
            dry_run=True,
            batch_limit=1,
            media_asset_ids=(uuid.uuid4(), uuid.uuid4()),
        )


def test_orphan_operation_request_rejects_selection_over_operation_limit() -> None:
    with pytest.raises(ValidationError):
        AdminMediaDeleteOrphansRequest(
            actor_user_id=uuid.uuid4(),
            dry_run=True,
            orphan_candidate_ids=tuple(f"candidate-{index}" for index in range(MAX_ADMIN_MEDIA_OPERATION_ITEMS + 1)),
        )


@pytest.mark.asyncio
async def test_create_scan_run_persists_aggregate_summary_without_key_trace() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    orphan_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    uow = StubUnitOfWork()
    storage = FakeStorage(pages=[(_storage_object(orphan_key),)])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.create_scan_run(
        AdminMediaCreateScanRunRequest(
            actor_user_id=actor_id,
            reason=f"investigate {orphan_key.to_wire_value()}",
            limit=1,
        )
    )

    assert result.status == AdminMediaScanRunStatus.COMPLETED
    assert result.actor_user_id == actor_id
    assert result.summary is not None
    assert result.summary.scanned_count == 1
    assert result.summary.orphaned_storage_count == 1
    dumped = result.model_dump_json()
    assert orphan_key.to_wire_value() not in dumped
    assert "investigate" not in dumped
    assert "storage_key_digest" not in dumped
    assert "owner_breakdown" not in dumped


@pytest.mark.asyncio
async def test_create_scan_run_persists_failed_status_on_scan_error() -> None:
    actor_id = uuid.uuid4()
    uow = StubUnitOfWork()
    storage = FakeStorage(pages=[], list_objects_error=RuntimeError("storage backend unavailable"))
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.create_scan_run(
        AdminMediaCreateScanRunRequest(actor_user_id=actor_id, reason="routine scan", limit=1)
    )

    assert result.status == AdminMediaScanRunStatus.FAILED
    assert result.summary is None
    assert result.error_message == "storage backend unavailable"
    assert result.completed_at is not None

    detail = await usecase.get_scan_run(result.scan_run_id)
    assert detail.status == AdminMediaScanRunStatus.FAILED
    assert detail.error_message == "storage backend unavailable"


@pytest.mark.asyncio
async def test_scan_run_list_and_detail_are_repository_backed() -> None:
    actor_id = uuid.uuid4()
    uow = StubUnitOfWork()
    storage = FakeStorage(pages=[()])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)
    created = await usecase.create_scan_run(
        AdminMediaCreateScanRunRequest(actor_user_id=actor_id, reason="routine scan", limit=1)
    )

    listed = await usecase.list_scan_runs()
    detail = await usecase.get_scan_run(created.scan_run_id)

    assert listed.items[0].scan_run_id == created.scan_run_id
    assert detail.scan_run_id == created.scan_run_id
    assert detail.status == AdminMediaScanRunStatus.COMPLETED


@pytest.mark.asyncio
async def test_get_scan_run_raises_not_found_for_missing_run() -> None:
    usecase = AdminMediaUseCase(uow=StubUnitOfWork(), storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    with pytest.raises(AppException) as exc_info:
        await usecase.get_scan_run(uuid.uuid4())

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


def _asset(*, owner_user_id: uuid.UUID, state: MediaAssetState) -> MediaAsset:
    asset_id = uuid.uuid4()
    return MediaAsset(
        id=asset_id,
        owner_user_id=owner_user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="image.jpg",
        source_size_bytes=512,
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(days=1) if state is MediaAssetState.TEMPORARY else None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaKeyBuilder.asset(owner_user_id, asset_id, "original", "jpg"),
                content_type="image/jpeg",
                size_bytes=512,
                image_properties=AssetImageProperties(width=1, height=1),
            )
        ],
    )


def _storage_object(key: MediaObjectKey) -> MediaObjectInfo:
    return MediaObjectInfo(
        key=key,
        size_bytes=512,
        last_modified=datetime.now(UTC) - timedelta(days=2),
        content_type="image/jpeg",
        attributes=BlobAttributes(original_filename="orphan.jpg"),
    )
