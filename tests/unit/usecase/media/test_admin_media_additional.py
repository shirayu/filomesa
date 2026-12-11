"""Additional admin media use case branch tests."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.media.admin_media_models import (
    AdminMediaAssetListRequest,
    AdminMediaAssetOperationRequest,
    AdminMediaDeleteOrphansRequest,
    AdminMediaItemResultStatus,
    AdminMediaOrphanListRequest,
)
from filomesa.usecase.media.admin_media_orphan_scan import delete_orphan_candidates
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.media.test_admin_media import FakeStorage, _asset, _storage_object


@pytest.mark.asyncio
async def test_list_assets_maps_repository_records_to_response_items() -> None:
    owner_id = uuid.uuid4()
    asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    await media_repo.create(asset)
    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    result = await usecase.list_assets(AdminMediaAssetListRequest(owner_user_id=owner_id))

    assert len(result.items) == 1
    assert result.items[0].media_asset_id == asset.id
    assert result.items[0].owner_user_id == owner_id
    assert result.items[0].stored_size_bytes == 512
    assert result.items[0].variants_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("cursor", ["not-a-number", "-1", "1.5", ""])
async def test_list_assets_rejects_invalid_or_negative_cursor_instead_of_falling_back_to_first_page(
    cursor: str,
) -> None:
    owner_id = uuid.uuid4()
    uow = StubUnitOfWork()
    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[]), claim_retry_seconds=900)

    with pytest.raises(AppException) as exc_info:
        await usecase.list_assets(AdminMediaAssetListRequest(owner_user_id=owner_id, cursor=cursor))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_retry_deleting_deletes_asset_already_in_deleting_state() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    asset.claim_deletion()
    storage_key = asset.variants[0].storage_key
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    await media_repo.create(asset)
    storage = FakeStorage(pages=[])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.retry_deleting(
        AdminMediaAssetOperationRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="retry failed delete",
            media_asset_ids=(asset.id,),
        )
    )

    assert result.deleted_count == 1
    assert result.items[0].status == AdminMediaItemResultStatus.DELETED
    assert asset.id not in media_repo.assets
    assert storage.deleted_prefixes == [MediaObjectPrefix.parse(storage_key.to_wire_value().rsplit("/", 1)[0] + "/")]


@pytest.mark.asyncio
async def test_retry_deleting_dry_run_reports_would_delete_without_deleting() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    asset.claim_deletion()
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    await media_repo.create(asset)
    storage = FakeStorage(pages=[])
    usecase = AdminMediaUseCase(uow=uow, storage=storage, claim_retry_seconds=900)

    result = await usecase.retry_deleting(
        AdminMediaAssetOperationRequest(
            actor_user_id=actor_id,
            dry_run=True,
            media_asset_ids=(asset.id,),
        )
    )

    assert result.deleted_count == 0
    assert result.items[0].status == AdminMediaItemResultStatus.WOULD_DELETE
    assert asset.id in media_repo.assets
    assert storage.deleted_prefixes == []


@pytest.mark.asyncio
async def test_list_orphans_returns_empty_when_page_has_no_eligible_objects() -> None:
    obj = _storage_object(MediaObjectKey("media/not-a-uuid/pending/file.jpg"))
    usecase = AdminMediaUseCase(uow=StubUnitOfWork(), storage=FakeStorage(pages=[(obj,)]), claim_retry_seconds=900)

    result = await usecase.list_orphans(AdminMediaOrphanListRequest(older_than_seconds=24 * 3600))

    assert result.items == ()
    assert result.scanned_count == 1


@pytest.mark.asyncio
async def test_list_orphans_excludes_storage_keys_referenced_by_existing_variants() -> None:
    owner_id = uuid.uuid4()
    asset = _asset(owner_user_id=owner_id, state=MediaAssetState.PERSISTENT)
    obj = _storage_object(asset.variants[0].storage_key)
    uow = StubUnitOfWork()
    media_repo = uow.media_asset
    await media_repo.create(asset)
    usecase = AdminMediaUseCase(uow=uow, storage=FakeStorage(pages=[(obj,)]), claim_retry_seconds=900)

    result = await usecase.list_orphans(AdminMediaOrphanListRequest(older_than_seconds=24 * 3600))

    assert result.items == ()
    assert result.scanned_count == 1


@pytest.mark.asyncio
async def test_delete_orphans_dry_run_reports_selected_and_missing_candidates() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    orphan_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    obj = _storage_object(orphan_key)
    storage = FakeStorage(pages=[(obj,)])
    usecase = AdminMediaUseCase(uow=StubUnitOfWork(), storage=storage, claim_retry_seconds=900)
    listed = await AdminMediaUseCase(
        StubUnitOfWork(), FakeStorage(pages=[(obj,)]), claim_retry_seconds=900
    ).list_orphans(AdminMediaOrphanListRequest(older_than_seconds=24 * 3600))

    result = await usecase.delete_orphans(
        AdminMediaDeleteOrphansRequest(
            actor_user_id=actor_id,
            dry_run=True,
            orphan_candidate_ids=(listed.items[0].orphan_candidate_id, "missing-candidate"),
            older_than_seconds=24 * 3600,
        )
    )

    assert [item.status for item in result.items] == [
        AdminMediaItemResultStatus.WOULD_DELETE,
        AdminMediaItemResultStatus.WOULD_SKIP,
    ]
    assert result.deleted_count == 0
    assert storage.deleted_keys == []


@pytest.mark.asyncio
async def test_delete_orphans_marks_candidate_failed_when_private_object_key_trace_is_missing() -> None:
    owner_id = uuid.uuid4()
    orphan_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    storage = FakeStorage(pages=[(_storage_object(orphan_key),)])
    candidate = (
        await AdminMediaUseCase(StubUnitOfWork(), storage, claim_retry_seconds=900).list_orphans(
            AdminMediaOrphanListRequest(older_than_seconds=24 * 3600)
        )
    ).items[0]
    detached_candidate = type(candidate).model_validate(candidate.model_dump())

    result = await delete_orphan_candidates(
        storage,
        (detached_candidate.orphan_candidate_id,),
        [detached_candidate],
    )

    assert result.failed_count == 1
    assert result.items[0].status == AdminMediaItemResultStatus.FAILED
    assert result.items[0].message == "Candidate expired"


@pytest.mark.asyncio
async def test_delete_orphans_marks_storage_delete_exception_as_failed() -> None:
    actor_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    orphan_key = MediaKeyBuilder.message(owner_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    obj = _storage_object(orphan_key)
    storage = FakeStorage(
        pages=[(obj,)],
        delete_error=RuntimeError("delete failed"),
    )
    usecase = AdminMediaUseCase(uow=StubUnitOfWork(), storage=storage, claim_retry_seconds=900)
    listed = await AdminMediaUseCase(
        StubUnitOfWork(), FakeStorage(pages=[(obj,)]), claim_retry_seconds=900
    ).list_orphans(AdminMediaOrphanListRequest(older_than_seconds=24 * 3600))

    result = await usecase.delete_orphans(
        AdminMediaDeleteOrphansRequest(
            actor_user_id=actor_id,
            dry_run=False,
            reason="cleanup orphan",
            orphan_candidate_ids=(listed.items[0].orphan_candidate_id,),
            older_than_seconds=24 * 3600,
        )
    )

    assert result.failed_count == 1
    assert result.items[0].status == AdminMediaItemResultStatus.FAILED
    assert result.items[0].message == "Storage delete failed"
    assert storage.deleted_keys == []
