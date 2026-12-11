"""Media representation endpoint tests."""

import hashlib
import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import Request, UploadFile

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_asset import (
    MediaProcessingSource,
    MediaPurpose,
    MediaRepresentation,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.api.media import get_media_content, get_media_references, list_user_media, upload_media
from filomesa.presentation.api.media_management import (
    cleanup_user_media,
    delete_pending_media,
    delete_user_media,
)
from filomesa.presentation.schemas.requests.media import (
    MediaCleanupRequest,
    MediaDeleteRequest,
    MediaPendingDeleteRequest,
    UploadPurpose,
)
from filomesa.usecase.media.delete_media_asset import DeleteMediaAssetResult
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaResult
from filomesa.usecase.media.get_media_content import MediaContentResult
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCaseResponse, MediaReferenceItem
from filomesa.usecase.media.inventory_models import (
    CleanupUserMediaUseCaseResponse,
    ListUserMediaUseCaseRequest,
    ListUserMediaUseCaseResponse,
    MediaListSummary,
    MediaSortOrder,
    UserMediaItemStatus,
)
from filomesa.usecase.media.upload_media import MediaUploadResult
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_content_uses_representation_and_sets_private_cache_headers() -> None:
    user_id = uuid4()
    asset_id = uuid4()
    user = make_typed_double(User, id=user_id)
    request = MagicMock(spec=Request)
    request.headers = {}
    usecase = AsyncMock()
    usecase.execute.return_value = MediaContentResult(
        data=b"image",
        content_type="image/avif",
        size_bytes=5,
        original_filename="photo.png",
        download_filename="photo.avif",
    )

    response = await get_media_content(
        request=request,
        media_asset_id=asset_id,
        representation=MediaRepresentation.PREVIEW,
        current_user=user,
        usecase=usecase,
    )

    assert response.body == b"image"
    assert response.media_type == "image/avif"
    assert response.headers["cache-control"] == "private, no-cache"
    usecase.execute.assert_awaited_once_with(
        user_id=user_id,
        media_asset_id=asset_id,
        representation=MediaRepresentation.PREVIEW,
    )


@pytest.mark.asyncio
async def test_download_sets_safe_content_disposition() -> None:
    request = MagicMock(spec=Request)
    request.headers = {}
    usecase = AsyncMock()
    usecase.execute.return_value = MediaContentResult(
        data=b"image",
        content_type="image/avif",
        size_bytes=5,
        original_filename="photo 1.jpg",
        download_filename="photo 1.avif",
    )
    response = await get_media_content(
        request=request,
        media_asset_id=uuid4(),
        representation=MediaRepresentation.DOWNLOAD,
        current_user=make_typed_double(User, id=uuid4()),
        usecase=usecase,
    )
    assert response.headers["content-disposition"] == "attachment; filename*=UTF-8''photo%201.avif"


@pytest.mark.asyncio
async def test_list_forwards_filters_and_sort_to_usecase() -> None:
    user_id = uuid4()
    request = MagicMock(spec=Request)
    request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 3600
    usecase = AsyncMock()
    usecase.execute.return_value = ListUserMediaUseCaseResponse(
        items=(),
        next_cursor=None,
        summary=MediaListSummary(
            total_source_size_bytes=0,
            total_original_variant_size_bytes=0,
            total_stored_size_bytes=0,
            total_variants_count=0,
            temporary_count=0,
            in_use_count=0,
            unreferenced_count=0,
            vision_count=0,
            audio_count=0,
            document_count=0,
        ),
    )

    await list_user_media(
        request=request,
        status=UserMediaItemStatus.IN_USE,
        purpose=MediaPurpose.VISION,
        sort=MediaSortOrder.SIZE_DESC,
        limit=25,
        cursor="10",
        current_user=make_typed_double(User, id=user_id),
        usecase=usecase,
    )

    usecase.execute.assert_awaited_once_with(
        ListUserMediaUseCaseRequest(
            user_id=user_id,
            status=UserMediaItemStatus.IN_USE,
            purpose=MediaPurpose.VISION,
            sort=MediaSortOrder.SIZE_DESC,
            limit=25,
            cursor="10",
            pending_retention_seconds=3600,
        )
    )


@pytest.mark.asyncio
async def test_get_media_references_returns_mapped_response() -> None:
    user_id = uuid4()
    asset_id = uuid4()
    session_id = uuid4()
    message_id = uuid4()
    created_at = datetime.now(UTC)
    current_user = make_typed_double(User, id=user_id)

    usecase = AsyncMock()
    usecase.execute.return_value = GetMediaReferencesUseCaseResponse(
        items=(
            MediaReferenceItem(
                session_id=session_id,
                session_title="My Session",
                message_id=message_id,
                message_role=MessageRole.USER,
                created_at=created_at,
            ),
        )
    )

    response = await get_media_references(
        media_asset_id=asset_id,
        current_user=current_user,
        usecase=usecase,
    )

    assert len(response.items) == 1
    assert response.items[0].session_id == session_id
    assert response.items[0].message_id == message_id
    usecase.execute.assert_awaited_once_with(user_id=user_id, media_asset_id=asset_id)


@pytest.mark.asyncio
async def test_delete_user_media() -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)
    asset_id_1 = uuid4()
    asset_id_2 = uuid4()
    body = MediaDeleteRequest(media_asset_ids=[asset_id_1, asset_id_2])

    usecase = AsyncMock()

    def mock_execute(user_id: UUID, media_asset_id: UUID) -> DeleteMediaAssetResult:
        return DeleteMediaAssetResult(media_asset_id=media_asset_id)

    usecase.execute.side_effect = mock_execute

    response = await delete_user_media(
        body=body,
        current_user=current_user,
        usecase=usecase,
    )

    assert response.deleted_asset_ids == [asset_id_1, asset_id_2]
    assert usecase.execute.call_count == 2
    usecase.execute.assert_any_call(user_id=user_id, media_asset_id=asset_id_1)
    usecase.execute.assert_any_call(user_id=user_id, media_asset_id=asset_id_2)


@pytest.mark.asyncio
async def test_delete_pending_media() -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)
    asset_id_1 = uuid4()
    body = MediaPendingDeleteRequest(media_asset_ids=[asset_id_1])

    usecase = AsyncMock()
    usecase.execute.return_value = DeletePendingMediaResult(deleted_asset_ids=(asset_id_1,))

    response = await delete_pending_media(
        body=body,
        current_user=current_user,
        usecase=usecase,
    )

    assert response.deleted_asset_ids == [asset_id_1]
    usecase.execute.assert_awaited_once_with(user_id=user_id, media_asset_ids=[asset_id_1])


@pytest.mark.asyncio
async def test_cleanup_user_media() -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)
    body = MediaCleanupRequest(delete_expired_pending=True)

    usecase = AsyncMock()
    usecase.execute.return_value = CleanupUserMediaUseCaseResponse(
        deleted_count=5,
        skipped_count=2,
        deleted_keys=(),
        next_cursor="cursor_123",
    )

    response = await cleanup_user_media(
        body=body,
        current_user=current_user,
        usecase=usecase,
    )

    assert response.deleted_count == 5
    assert response.skipped_count == 2
    assert response.next_cursor == "cursor_123"

    usecase.execute.assert_awaited_once()
    args = usecase.execute.call_args[0][0]
    assert args.user_id == user_id
    assert args.delete_orphaned_storage is True
    assert args.delete_expired_pending is True


@pytest.mark.asyncio
async def test_upload_media_endpoint_success() -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)

    # Mock UploadFile
    mock_file = AsyncMock(spec=UploadFile)
    mock_file.content_type = "image/jpeg"
    mock_file.read = AsyncMock(return_value=b"raw_data")
    mock_file.filename = "photo.jpg"

    # Mock Request
    request = MagicMock(spec=Request)
    request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 3600

    expected_media_asset_id = uuid4()
    usecase = AsyncMock()
    usecase.execute.return_value = MediaUploadResult(
        media_asset_id=expected_media_asset_id,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        content_type="image/avif",
        source_size_bytes=100,
        original_variant_size_bytes=50,
        processing_source=MediaProcessingSource.RAW,
    )

    response = await upload_media(
        request=request,
        file=mock_file,
        purpose=UploadPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        current_user=current_user,
        usecase=usecase,
    )

    assert response.media_asset_id == expected_media_asset_id
    assert response.content_type == "image/avif"
    usecase.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_upload_media_endpoint_logs_failure_category(caplog: pytest.LogCaptureFixture) -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)

    mock_file = AsyncMock(spec=UploadFile)
    mock_file.content_type = "image/jpeg"
    mock_file.read = AsyncMock(return_value=b"raw_data")
    mock_file.filename = "photo.jpg"

    request = MagicMock(spec=Request)
    request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 3600

    usecase = AsyncMock()
    usecase.execute.side_effect = AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "busy")

    with caplog.at_level(logging.WARNING, logger="filomesa.presentation.api.media"):
        with pytest.raises(AppException):
            await upload_media(
                request=request,
                file=mock_file,
                purpose=UploadPurpose.VISION,
                processing_source=MediaProcessingSource.RAW,
                current_user=current_user,
                usecase=usecase,
            )

    records = [record for record in caplog.records if record.message == "Media upload failed"]
    assert len(records) == 1
    assert records[0].__dict__["upload_failure_category"] == "transform_busy"
    assert records[0].__dict__["error_code"] == MediaErrorCode.MEDIA_TRANSFORM_BUSY.value
    assert records[0].__dict__["user_id"] == str(user_id)
    assert records[0].__dict__["error_id"] == str(request.state.error_occurrence_context.error_id)


@pytest.mark.asyncio
async def test_upload_media_endpoint_logs_unexpected_failure(caplog: pytest.LogCaptureFixture) -> None:
    user_id = uuid4()
    current_user = make_typed_double(User, id=user_id)

    mock_file = AsyncMock(spec=UploadFile)
    mock_file.content_type = "image/jpeg"
    mock_file.read = AsyncMock(return_value=b"raw_data")
    mock_file.filename = "photo.jpg"

    request = MagicMock(spec=Request)
    request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 3600

    usecase = AsyncMock()
    usecase.execute.side_effect = RuntimeError("storage transport failed")

    with caplog.at_level(logging.ERROR, logger="filomesa.presentation.api.media"):
        with pytest.raises(RuntimeError, match="storage transport failed"):
            await upload_media(
                request=request,
                file=mock_file,
                purpose=UploadPurpose.VISION,
                processing_source=MediaProcessingSource.RAW,
                current_user=current_user,
                usecase=usecase,
            )

    records = [record for record in caplog.records if record.message == "Media upload failed"]
    assert len(records) == 1
    assert records[0].__dict__["upload_failure_category"] == "internal"
    assert records[0].__dict__["user_id"] == str(user_id)
    assert records[0].__dict__["error_id"] == str(request.state.error_occurrence_context.error_id)
    assert request.state.media_upload_failure_logged is True


@pytest.mark.asyncio
async def test_get_media_content_304_not_modified() -> None:
    user_id = uuid4()
    asset_id = uuid4()
    current_user = make_typed_double(User, id=user_id)

    data = b"image_data"
    etag = f'"{hashlib.sha256(data).hexdigest()}"'

    request = MagicMock(spec=Request)
    request.headers = {"if-none-match": etag}

    usecase = AsyncMock()
    usecase.execute.return_value = MediaContentResult(
        data=data,
        content_type="image/jpeg",
        size_bytes=10,
        original_filename="photo.jpg",
        download_filename="photo.jpg",
    )

    response = await get_media_content(
        request=request,
        media_asset_id=asset_id,
        representation=MediaRepresentation.PREVIEW,
        current_user=current_user,
        usecase=usecase,
    )

    assert response.status_code == 304
    assert response.body == b""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("purpose", "content_type", "limit"),
    [
        (UploadPurpose.VISION, "image/jpeg", 20 * 1024 * 1024),
        (UploadPurpose.AUDIO, "audio/wav", 25 * 1024 * 1024),
    ],
)
async def test_upload_media_reads_at_most_purpose_limit_plus_one(
    purpose: UploadPurpose, content_type: str, limit: int
) -> None:
    current_user = make_typed_double(User, id=uuid4())
    mock_file = AsyncMock(spec=UploadFile)
    mock_file.content_type = content_type
    mock_file.read = AsyncMock(return_value=b"raw_data")
    mock_file.filename = "f"
    request = MagicMock(spec=Request)
    request.app.state.settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 3600
    usecase = AsyncMock()
    usecase.execute.return_value = MediaUploadResult(
        media_asset_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        content_type=content_type,
        source_size_bytes=8,
        original_variant_size_bytes=8,
        processing_source=MediaProcessingSource.RAW,
    )

    await upload_media(
        request=request,
        file=mock_file,
        purpose=purpose,
        processing_source=MediaProcessingSource.RAW,
        current_user=current_user,
        usecase=usecase,
    )

    mock_file.read.assert_awaited_once_with(limit + 1)
