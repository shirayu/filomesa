"""Tests for ExportChatWithMediaUseCase."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    TextPart,
)
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.export.export_chat_with_media import (
    ExportChatWithMediaUseCase,
    ExportChatWithMediaUseCaseRequest,
)
from tests.factories import make_settlement_generation
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _settle(uow: StubUnitOfWork, session: ChatSession, selected_message_id: uuid.UUID | None) -> None:
    selection_kind = (
        RuntimeSelectionKind.SELECTED_LEAF if selected_message_id is not None else RuntimeSelectionKind.EMPTY
    )
    uow.durable_action.settlements[session.id] = SessionSettlementRecord(
        session_id=session.id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=session.revision,
        settlement_generation=make_settlement_generation(2),
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )


def _make_image_asset(user_id: uuid.UUID, *, size_bytes: int = 8) -> tuple[MediaAsset, bytes]:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.png")
    data = b"x" * size_bytes
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="photo.png",
        source_size_bytes=size_bytes,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/png",
                size_bytes=size_bytes,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    return asset, data


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def session_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_session(session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Media session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_collects_media_across_part_types_and_dedupes(
    uow: StubUnitOfWork,
    storage: AsyncMock,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    sample_session: ChatSession,
) -> None:
    """Image/input-audio/output-audio parts are all collected, with duplicates removed.

    DocumentPart collection is covered separately: MediaPurpose.DOCUMENT has no
    upload path (UploadPurpose has no DOCUMENT value) and select_media_variant
    rejects it, so a real DocumentPart media_asset_id cannot be produced by
    production code today. See test_document_part_media_is_not_yet_resolvable.
    """
    await uow.chat_session_command.create_session(sample_session)

    image_asset, image_data = _make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)

    input_audio_asset_id = uuid.uuid4()
    output_audio_asset_id = uuid.uuid4()
    for asset_id, content_type, ext in (
        (input_audio_asset_id, "audio/wav", "wav"),
        (output_audio_asset_id, "audio/wav", "wav"),
    ):
        storage_key = MediaObjectKey(f"media/{user_id}/{asset_id}/original.{ext}")
        asset = MediaAsset(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.AUDIO,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename=f"file.{ext}",
            source_size_bytes=4,
            created_at=datetime.now(UTC),
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.AUDIO,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=storage_key,
                    content_type=content_type,
                    size_bytes=4,
                    audio_properties=AudioProperties(duration_seconds=1.0),
                )
            ],
        )
        await uow.media_asset_command.create(asset)

    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id)
    message.parts = [
        TextPart(type=ContentPartType.TEXT, text="hi"),
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO, media_asset_id=input_audio_asset_id, media_type="audio/wav", format="wav"
        ),
        OutputAudioPart(
            type=ContentPartType.OUTPUT_AUDIO, media_asset_id=output_audio_asset_id, media_type="audio/wav"
        ),
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _settle(uow, sample_session, message.id)

    storage.get.return_value = image_data

    result = await ExportChatWithMediaUseCase(storage, uow).execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            max_media_total_bytes=10_000,
        )
    )

    resolved_ids = {item.media_asset_id for item in result.media_items}
    assert resolved_ids == {image_asset.id, input_audio_asset_id, output_audio_asset_id}
    assert len(result.media_items) == 3
    assert result.skipped_media_asset_ids == []


@pytest.mark.asyncio
async def test_document_part_media_is_skipped_not_fatal(
    uow: StubUnitOfWork,
    storage: AsyncMock,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    sample_session: ChatSession,
) -> None:
    """MediaPurpose.DOCUMENT has no selection policy yet; a DocumentPart reference raises INVALID_PURPOSE.

    This mirrors the existing domain policy (test_media_representation.py) and
    is a pre-existing gap tracked by the 01-01 scope note on DOCUMENT upload
    purpose. The use case must not let this per-item resolution failure abort
    the whole export: the unresolvable asset is recorded in
    skipped_media_asset_ids, matching the same "skip, don't fail" contract
    used for the size-limit path, and a resolvable image in the same session
    still exports successfully alongside it.
    """
    await uow.chat_session_command.create_session(sample_session)

    image_asset, image_data = _make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)

    document_asset_id = uuid.uuid4()
    storage_key = MediaObjectKey(f"media/{user_id}/{document_asset_id}/original.pdf")
    asset = MediaAsset(
        id=document_asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.DOCUMENT,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="file.pdf",
        source_size_bytes=4,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.DOCUMENT,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="application/pdf",
                size_bytes=4,
            )
        ],
    )
    await uow.media_asset_command.create(asset)

    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id)
    message.parts = [
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
        DocumentPart(type=ContentPartType.DOCUMENT, media_asset_id=document_asset_id, media_type="application/pdf"),
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _settle(uow, sample_session, message.id)

    storage.get.return_value = image_data

    result = await ExportChatWithMediaUseCase(storage, uow).execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            max_media_total_bytes=10_000,
        )
    )

    assert result.skipped_media_asset_ids == [document_asset_id]
    assert [item.media_asset_id for item in result.media_items] == [image_asset.id]


@pytest.mark.asyncio
async def test_other_users_media_is_excluded_by_ownership_check(
    uow: StubUnitOfWork,
    storage: AsyncMock,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    sample_session: ChatSession,
) -> None:
    """A media_asset_id owned by a different user must raise, not silently pass through.

    The owner-scoped metadata lookup in the history read never returns a foreign asset, so
    the persisted-output contract (INTERNAL_ERROR, no fabricated metadata) fails first.
    """
    await uow.chat_session_command.create_session(sample_session)
    other_user_id = uuid.uuid4()
    other_asset, _ = _make_image_asset(other_user_id)
    await uow.media_asset_command.create(other_asset)

    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id)
    message.parts = [
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=other_asset.id),
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _settle(uow, sample_session, message.id)

    with pytest.raises(AppException) as exc_info:
        await ExportChatWithMediaUseCase(storage, uow).execute(
            ExportChatWithMediaUseCaseRequest(
                session_id=session_id,
                user_id=user_id,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_media_exceeding_total_size_limit_is_skipped_not_fatal(
    uow: StubUnitOfWork,
    storage: AsyncMock,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    sample_session: ChatSession,
) -> None:
    """Exceeding the configured total byte budget skips the offending asset instead of failing the export."""
    await uow.chat_session_command.create_session(sample_session)

    small_asset, small_data = _make_image_asset(user_id, size_bytes=5)
    large_asset, large_data = _make_image_asset(user_id, size_bytes=20)
    await uow.media_asset_command.create(small_asset)
    await uow.media_asset_command.create(large_asset)

    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id)
    message.parts = [
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=small_asset.id),
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=large_asset.id),
    ]
    await uow.chat_message_command.add_session_message(session_id, message)
    _settle(uow, sample_session, message.id)

    storage.get.side_effect = [small_data, large_data]

    result = await ExportChatWithMediaUseCase(storage, uow).execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            max_media_total_bytes=10,
        )
    )

    assert [item.media_asset_id for item in result.media_items] == [small_asset.id]
    assert result.skipped_media_asset_ids == [large_asset.id]


@pytest.mark.asyncio
async def test_export_without_media_returns_empty_media_items(
    uow: StubUnitOfWork,
    storage: AsyncMock,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    sample_session: ChatSession,
) -> None:
    """A text-only session produces an empty media list without touching storage."""
    await uow.chat_session_command.create_session(sample_session)
    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id)
    await uow.chat_message_command.add_session_message(session_id, message)
    _settle(uow, sample_session, message.id)

    result = await ExportChatWithMediaUseCase(storage, uow).execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=session_id,
            user_id=user_id,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == []
    storage.get.assert_not_awaited()
