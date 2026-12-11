"""Tests for ExportTemporaryChatUseCase: include_media=true bytes resolution.

Independent-oracle discipline: expected media resolution branches and skip
counts are asserted against literal values fixed in this file, never
recomputed by calling the same use-case logic under test.

Synthetic identity and include_media=false cases live in
test_export_temporary_chat.py -- split to stay under the backend-test
line-count budget while sharing the same asset/message fixture builders
from _export_temporary_chat_helpers.py.
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    ContentPartType,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata, MediaAssetState
from filomesa.usecase.export.export_temporary_chat import (
    ExportTemporaryChatUseCase,
    ExportTemporaryChatUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

from ._export_temporary_chat_helpers import make_audio_asset, make_document_asset, make_image_asset, make_message


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.mark.asyncio
async def test_include_media_true_resolves_image_and_input_audio_bytes(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    image_asset, image_data = make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id)],
    )
    storage.get.return_value = image_data

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert len(result.media_items) == 1
    assert result.media_items[0].media_asset_id == image_asset.id
    assert result.media_part_metadata == {
        image_asset.id: MediaAssetPartMetadata(filename="photo.png", original_size_bytes=8)
    }
    assert result.media_items[0].data == image_data
    assert result.media_items[0].relative_path == f"media/{image_asset.id}_photo.png"
    assert result.skipped_media_asset_ids == []


@pytest.mark.asyncio
async def test_include_media_true_expired_temporary_asset_is_skipped(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    now = datetime(2024, 6, 1, tzinfo=UTC)
    uow.freeze_database_clock(now)
    expired_asset, _ = make_image_asset(user_id, state=MediaAssetState.TEMPORARY, expires_at=now - timedelta(seconds=1))
    await uow.media_asset_command.create(expired_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=expired_asset.id)],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == [expired_asset.id]
    storage.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_include_media_true_expiry_boundary_at_exact_now_is_expired(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    """expires_at <= now is expired, per 01-01.md's fixed boundary rule."""
    now = datetime(2024, 6, 1, tzinfo=UTC)
    uow.freeze_database_clock(now)
    boundary_asset, _ = make_image_asset(user_id, state=MediaAssetState.TEMPORARY, expires_at=now)
    await uow.media_asset_command.create(boundary_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=boundary_asset.id)],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.skipped_media_asset_ids == [boundary_asset.id]


@pytest.mark.asyncio
async def test_include_media_true_temporary_asset_not_yet_expired_resolves_bytes(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    now = datetime(2024, 6, 1, tzinfo=UTC)
    uow.freeze_database_clock(now)
    asset, data = make_image_asset(user_id, state=MediaAssetState.TEMPORARY, expires_at=now + timedelta(seconds=1))
    await uow.media_asset_command.create(asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )
    storage.get.return_value = data

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.skipped_media_asset_ids == []
    assert len(result.media_items) == 1


@pytest.mark.asyncio
async def test_include_media_true_persistent_asset_never_expires(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    now = datetime(2024, 6, 1, tzinfo=UTC)
    uow.freeze_database_clock(now)
    persistent_asset, data = make_image_asset(user_id, state=MediaAssetState.PERSISTENT)
    await uow.media_asset_command.create(persistent_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=persistent_asset.id)],
    )
    storage.get.return_value = data

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.skipped_media_asset_ids == []
    assert len(result.media_items) == 1


@pytest.mark.asyncio
async def test_include_media_true_storage_missing_is_skipped(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    image_asset, _ = make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id)],
    )
    storage.get.side_effect = FileNotFoundError()

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == [image_asset.id]


@pytest.mark.asyncio
async def test_include_media_true_total_size_cap_skips_overflowing_asset(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    small_asset, small_data = make_image_asset(user_id, size_bytes=5)
    large_asset, large_data = make_image_asset(user_id, size_bytes=20)
    await uow.media_asset_command.create(small_asset)
    await uow.media_asset_command.create(large_asset)
    message = make_message(
        user_id,
        [
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=small_asset.id),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=large_asset.id),
        ],
    )
    storage.get.side_effect = [small_data, large_data]

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10,
        )
    )

    assert [item.media_asset_id for item in result.media_items] == [small_asset.id]
    assert result.skipped_media_asset_ids == [large_asset.id]


@pytest.mark.asyncio
async def test_include_media_true_duplicate_reference_produces_one_member_and_no_extra_skip(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    image_asset, data = make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)
    message = make_message(
        user_id,
        [
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
        ],
    )
    storage.get.return_value = data

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert len(result.media_items) == 1
    assert result.skipped_media_asset_ids == []


@pytest.mark.asyncio
async def test_include_media_true_output_audio_part_always_skips_with_no_member(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    audio_asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(audio_asset)
    message = make_message(
        user_id,
        [OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=audio_asset.id, media_type="audio/wav")],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == [audio_asset.id]
    assert result.messages[0].parts == message.parts
    storage.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_include_media_true_document_part_always_skips_with_no_member(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    document_asset = make_document_asset(user_id)
    await uow.media_asset_command.create(document_asset)
    message = make_message(
        user_id,
        [DocumentPart(type=ContentPartType.DOCUMENT, media_asset_id=document_asset.id, media_type="application/pdf")],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == [document_asset.id]


@pytest.mark.asyncio
async def test_include_media_true_duplicate_skip_reference_is_not_double_recorded(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    """Two OutputAudioPart references to the same asset each trigger a skip attempt,
    but mark_skipped's dedup guard must record the asset id only once."""
    audio_asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(audio_asset)
    message = make_message(
        user_id,
        [
            OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=audio_asset.id, media_type="audio/wav"),
            OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=audio_asset.id, media_type="audio/wav"),
        ],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.skipped_media_asset_ids == [audio_asset.id]


@pytest.mark.asyncio
async def test_include_media_true_owner_mismatch_raises_upload_not_found(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    other_user_id = uuid.uuid4()
    other_asset, _ = make_image_asset(other_user_id)
    await uow.media_asset_command.create(other_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=other_asset.id)],
    )

    with pytest.raises(AppException) as exc_info:
        await ExportTemporaryChatUseCase(storage, uow).execute(
            ExportTemporaryChatUseCaseRequest(
                user_id=user_id,
                session_title=None,
                messages=[message],
                include_media=True,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_include_media_true_deleting_asset_raises_media_integrity_error(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    asset, _ = make_image_asset(user_id)
    asset.claim_deletion()
    await uow.media_asset_command.create(asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )

    with pytest.raises(AppException) as exc_info:
        await ExportTemporaryChatUseCase(storage, uow).execute(
            ExportTemporaryChatUseCaseRequest(
                user_id=user_id,
                session_title=None,
                messages=[message],
                include_media=True,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_full_content_part_set_is_preserved_in_document(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    """A message with every non-media, non-role-restricted ContentPart type survives untouched.

    ReasoningPart is assistant-only (see ChatMessage._derive_text_content) and is exercised
    separately by the route-level full-content-part-set fixture with an assistant message.
    """
    unknown_part: ContentPart = UnknownPart(type="future_part", extra_field="kept")  # pyright: ignore[reportCallIssue]  # UnknownPart allows extra fields at runtime (ConfigDict(extra="allow")); pyright's generated __init__ does not model them.
    message = make_message(
        user_id,
        [
            TextPart(type=ContentPartType.TEXT, text="hi"),
            TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename="notes.txt", text="notes"),
            unknown_part,
        ],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.messages[0].parts == message.parts


@pytest.mark.asyncio
async def test_include_media_false_still_returns_owner_checked_part_metadata(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    audio_asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(audio_asset)
    message = make_message(
        user_id,
        [
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=audio_asset.id,
                media_type="audio/wav",
                format="wav",
            )
        ],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_part_metadata == {
        audio_asset.id: MediaAssetPartMetadata(filename="voice.wav", original_size_bytes=4)
    }
    storage.get.assert_not_called()


@pytest.mark.asyncio
async def test_text_only_snapshot_returns_empty_part_metadata(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[make_message(user_id, [TextPart(type=ContentPartType.TEXT, text="plain")])],
            include_media=True,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_part_metadata == {}
