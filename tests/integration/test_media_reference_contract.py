"""Cross-session media re-reference and part/asset contract regression coverage.

Covers cross-session media references: persistent asset round-trips and the
part-kind/purpose/content-type/format validation contract owned by
save_message_internal.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart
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
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.media_models import ChatMessageMediaAssetModel, MediaAssetModel
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


async def _create_vision_asset(
    media_repo: MediaAssetRepositoryImpl,
    owner_id: uuid.UUID,
    *,
    state: MediaAssetState,
    now: datetime,
    content_type: str = "image/avif",
) -> MediaAsset:
    asset_id = uuid.uuid4()
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="photo.jpg",
        source_size_bytes=10,
        created_at=now,
        expires_at=(now + timedelta(hours=1)) if state == MediaAssetState.TEMPORARY else None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{owner_id}/{asset_id}/original.avif"),
                content_type=content_type,
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    return await media_repo.create(asset)


async def _create_audio_asset(
    media_repo: MediaAssetRepositoryImpl,
    owner_id: uuid.UUID,
    *,
    state: MediaAssetState,
    now: datetime,
    content_type: str = "audio/wav",
) -> MediaAsset:
    asset_id = uuid.uuid4()
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="clip.wav",
        source_size_bytes=10,
        created_at=now,
        expires_at=(now + timedelta(hours=1)) if state == MediaAssetState.TEMPORARY else None,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{owner_id}/{asset_id}/original.wav"),
                content_type=content_type,
                size_bytes=8,
                audio_properties=AudioProperties(duration_seconds=1.0),
            )
        ],
    )
    return await media_repo.create(asset)


@pytest.mark.asyncio
async def test_persistent_vision_asset_is_reusable_from_a_new_session(db_session: AsyncSession) -> None:
    """A persistent image asset referenced in session A can be referenced again from session B.

    Round-trips both messages from independent readback and confirms the asset stays
    persistent (state/expires_at unchanged) rather than being treated as a fresh temporary upload.
    """
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    asset = await _create_vision_asset(media_repo, user_id, state=MediaAssetState.PERSISTENT, now=now)

    session_a_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_a_id, user_id, title="Session A", created_at=now, last_activity=now)
    )
    message_a_id = uuid.uuid4()
    part_a_id = uuid.uuid4()
    message_a = build_test_message(
        message_a_id, session_a_id, user_id, role=DomainMessageRole.USER, content="first use", created_at=now
    )
    message_a.parts.append(
        ImagePart(id=part_a_id, type=ContentPartType.IMAGE, media_asset_id=asset.id, media_type="image/avif")
    )
    await message_repo.add_session_message(session_a_id, message_a)

    session_b_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_b_id, user_id, title="Session B", created_at=now, last_activity=now)
    )
    message_b_id = uuid.uuid4()
    part_b_id = uuid.uuid4()
    message_b = build_test_message(
        message_b_id, session_b_id, user_id, role=DomainMessageRole.USER, content="reused in session B", created_at=now
    )
    message_b.parts.append(
        ImagePart(id=part_b_id, type=ContentPartType.IMAGE, media_asset_id=asset.id, media_type="image/avif")
    )
    saved_b = await message_repo.add_session_message(session_b_id, message_b)
    assert saved_b.id == message_b_id

    # Independent readback: message parts and the reference row for session B.
    readback_b = await message_repo.get_message_by_id(message_b_id)
    assert readback_b is not None
    assert [p.id for p in readback_b.parts if isinstance(p, ImagePart)] == [part_b_id]

    ref_b = (
        await db_session.execute(
            select(ChatMessageMediaAssetModel).where(
                ChatMessageMediaAssetModel.chat_message_id == message_b_id,
                ChatMessageMediaAssetModel.part_id == part_b_id,
                ChatMessageMediaAssetModel.media_asset_id == asset.id,
            )
        )
    ).scalar_one_or_none()
    assert ref_b is not None

    # Asset must remain persistent and untouched by the second reference.
    db_asset = await db_session.get(MediaAssetModel, asset.id)
    assert db_asset is not None
    assert db_asset.state == MediaAssetState.PERSISTENT
    assert db_asset.expires_at is None

    # Session A's reference row/state must be unaffected.
    ref_a = (
        await db_session.execute(
            select(ChatMessageMediaAssetModel).where(
                ChatMessageMediaAssetModel.chat_message_id == message_a_id,
                ChatMessageMediaAssetModel.part_id == part_a_id,
                ChatMessageMediaAssetModel.media_asset_id == asset.id,
            )
        )
    ).scalar_one_or_none()
    assert ref_a is not None


@pytest.mark.asyncio
async def test_temporary_asset_transitions_persistent_and_persistent_asset_is_noop(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )

    temp_asset = await _create_vision_asset(media_repo, user_id, state=MediaAssetState.TEMPORARY, now=now)
    msg1 = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="first", created_at=now
    )
    msg1.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=temp_asset.id, media_type="image/avif"))
    await message_repo.add_session_message(session_id, msg1)

    db_asset_after_first = await db_session.get(MediaAssetModel, temp_asset.id)
    assert db_asset_after_first is not None
    assert db_asset_after_first.state == MediaAssetState.PERSISTENT
    assert db_asset_after_first.expires_at is None

    msg2 = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="second", created_at=now
    )
    msg2.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=temp_asset.id, media_type="image/avif"))
    await message_repo.add_session_message(session_id, msg2)

    db_asset_after_second = await db_session.get(MediaAssetModel, temp_asset.id)
    assert db_asset_after_second is not None
    assert db_asset_after_second.state == MediaAssetState.PERSISTENT
    assert db_asset_after_second.expires_at is None


@pytest.mark.asyncio
async def test_vision_part_referencing_audio_asset_is_rejected(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    audio_asset = await _create_audio_asset(media_repo, user_id, state=MediaAssetState.PERSISTENT, now=now)

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="bad", created_at=now
    )
    msg.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=audio_asset.id, media_type="audio/wav"))

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    assert await message_repo.get_message_by_id(message_id) is None
    db_asset = await db_session.get(MediaAssetModel, audio_asset.id)
    assert db_asset is not None
    assert db_asset.state == MediaAssetState.PERSISTENT
    assert db_asset.expires_at is None
    ref = (
        await db_session.execute(
            select(ChatMessageMediaAssetModel).where(
                ChatMessageMediaAssetModel.media_asset_id == audio_asset.id,
            )
        )
    ).scalar_one_or_none()
    assert ref is None


@pytest.mark.asyncio
async def test_audio_part_referencing_vision_asset_is_rejected(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    vision_asset = await _create_vision_asset(media_repo, user_id, state=MediaAssetState.PERSISTENT, now=now)

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="bad", created_at=now
    )
    msg.parts.append(
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=vision_asset.id,
            media_type="image/avif",
            format="wav",
        )
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert await message_repo.get_message_by_id(message_id) is None


@pytest.mark.asyncio
async def test_image_part_media_type_mismatch_is_rejected(db_session: AsyncSession) -> None:
    """The frontend must send the canonical AVIF content type, not the raw upload MIME."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    # Registered original variant is canonical AVIF (post server-side transform).
    vision_asset = await _create_vision_asset(
        media_repo, user_id, state=MediaAssetState.TEMPORARY, now=now, content_type="image/avif"
    )

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="mismatch", created_at=now
    )
    # Simulates a stale client sending the pre-transform upload MIME instead of the canonical type.
    msg.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=vision_asset.id, media_type="image/jpeg"))

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    assert await message_repo.get_message_by_id(message_id) is None
    db_asset = await db_session.get(MediaAssetModel, vision_asset.id)
    assert db_asset is not None
    assert db_asset.state == MediaAssetState.TEMPORARY
    assert db_asset.expires_at is not None


@pytest.mark.asyncio
async def test_audio_part_format_mismatch_is_rejected(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    audio_asset = await _create_audio_asset(
        media_repo, user_id, state=MediaAssetState.PERSISTENT, now=now, content_type="audio/wav"
    )

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="bad format", created_at=now
    )
    msg.parts.append(
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=audio_asset.id,
            media_type="audio/wav",
            format="mp3",  # wav must map to "wav", not "mp3"
        )
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert await message_repo.get_message_by_id(message_id) is None


@pytest.mark.asyncio
async def test_audio_part_media_type_mismatch_is_rejected(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    audio_asset = await _create_audio_asset(
        media_repo, user_id, state=MediaAssetState.TEMPORARY, now=now, content_type="audio/wav"
    )

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="bad media type", created_at=now
    )
    msg.parts.append(
        InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=audio_asset.id,
            media_type="audio/mpeg",
            format="wav",
        )
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert await message_repo.get_message_by_id(message_id) is None

    db_asset = await db_session.get(MediaAssetModel, audio_asset.id)
    assert db_asset is not None
    assert db_asset.state == MediaAssetState.TEMPORARY
    assert db_asset.expires_at is not None


@pytest.mark.asyncio
async def test_audio_part_with_matching_media_type_and_format_is_persisted(
    db_session: AsyncSession,
) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    audio_asset = await _create_audio_asset(
        media_repo, user_id, state=MediaAssetState.TEMPORARY, now=now, content_type="audio/wav"
    )

    message_id = uuid.uuid4()
    audio_part = InputAudioPart(
        type=ContentPartType.INPUT_AUDIO,
        media_asset_id=audio_asset.id,
        media_type="audio/wav",
        format="wav",
    )
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="valid audio", created_at=now
    )
    msg.parts.append(audio_part)

    saved = await message_repo.add_session_message(session_id, msg)
    assert saved.id == message_id

    readback = await message_repo.get_message_by_id(message_id)
    assert readback is not None
    assert len(readback.parts) == 2
    persisted_audio = readback.parts[1]
    assert isinstance(persisted_audio, InputAudioPart)
    assert persisted_audio.media_asset_id == audio_asset.id
    assert persisted_audio.media_type == "audio/wav"
    assert persisted_audio.format == "wav"

    db_asset = await db_session.get(MediaAssetModel, audio_asset.id)
    assert db_asset is not None
    assert db_asset.state == MediaAssetState.PERSISTENT
    assert db_asset.expires_at is None
    ref = (
        await db_session.execute(
            select(ChatMessageMediaAssetModel).where(
                ChatMessageMediaAssetModel.chat_message_id == message_id,
                ChatMessageMediaAssetModel.part_id == audio_part.id,
                ChatMessageMediaAssetModel.media_asset_id == audio_asset.id,
            )
        )
    ).scalar_one_or_none()
    assert ref is not None


@pytest.mark.asyncio
async def test_rejected_message_does_not_partially_persist_text_part(db_session: AsyncSession) -> None:
    """A message with a valid text part and an invalid media part must not partially save."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session", created_at=now, last_activity=now)
    )
    audio_asset = await _create_audio_asset(media_repo, user_id, state=MediaAssetState.PERSISTENT, now=now)

    message_id = uuid.uuid4()
    msg = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="text plus bad image", created_at=now
    )
    msg.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=audio_asset.id, media_type="audio/wav"))

    with pytest.raises(AppException):
        await message_repo.add_session_message(session_id, msg)

    assert await message_repo.get_message_by_id(message_id) is None
    assert await message_repo.list_session_messages(session_id, 0, None, "asc") == []
