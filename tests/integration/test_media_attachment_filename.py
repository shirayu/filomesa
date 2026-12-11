"""Regression coverage for reference-only media parts and the asset metadata query."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetPartMetadata,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from filomesa.presentation.mappers import build_chat_message_response, build_domain_messages
from filomesa.presentation.schemas.requests.chat import SaveChatMessageRequest
from filomesa.presentation.schemas.responses.chat import ImagePartResponse
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


async def _create_asset(
    media_repo: MediaAssetRepositoryImpl,
    owner_id: uuid.UUID,
    *,
    purpose: MediaPurpose,
    original_filename: str | None,
    now: datetime,
) -> MediaAsset:
    asset_id = uuid.uuid4()
    is_image = purpose is MediaPurpose.VISION
    content_type = "image/avif" if is_image else "audio/wav"
    variant = MediaVariant(
        purpose=purpose,
        kind=MediaVariantKind.ORIGINAL,
        storage_key=MediaObjectKey(f"media/{owner_id}/{asset_id}/original"),
        content_type=content_type,
        size_bytes=8,
        image_properties=ImageProperties(width=10, height=10) if is_image else None,
        audio_properties=AudioProperties(duration_seconds=1.0) if not is_image else None,
    )
    return await media_repo.create(
        MediaAsset(
            id=asset_id,
            owner_user_id=owner_id,
            source=MediaSource.UPLOAD,
            purpose=purpose,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.TEMPORARY,
            original_filename=original_filename,
            source_size_bytes=10,
            created_at=now,
            expires_at=now + timedelta(hours=1),
            variants=[variant],
        )
    )


@pytest.mark.asyncio
async def test_saved_media_parts_are_references_and_legacy_part_keys_are_dropped_on_readback(
    db_session: AsyncSession,
) -> None:
    """Parts persist only their asset reference; retained JSON with legacy metadata keys still reads."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="References", created_at=now, last_activity=now)
    )
    image_asset = await _create_asset(
        media_repo, user_id, purpose=MediaPurpose.VISION, original_filename="photo-from-asset.jpg", now=now
    )
    audio_asset = await _create_asset(
        media_repo, user_id, purpose=MediaPurpose.AUDIO, original_filename="audio-from-asset.wav", now=now
    )
    message_id = uuid.uuid4()
    message = build_test_message(
        message_id, session_id, user_id, role=DomainMessageRole.USER, content="attachments", created_at=now
    )
    message.parts.extend(
        [
            ImagePart(type=ContentPartType.IMAGE, media_asset_id=image_asset.id, media_type="image/avif"),
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=audio_asset.id,
                media_type="audio/wav",
                format="wav",
            ),
        ]
    )
    await message_repo.add_session_message(session_id, message)

    stored = await db_session.get(InfraChatMessage, message_id)
    assert stored is not None
    media_rows = [row for row in stored.parts if row["type"] in {"image", "input_audio"}]
    assert [sorted(row) for row in media_rows] == [
        sorted(["id", "type", "media_type", "media_asset_id", "quality_hint"]),
        sorted(["id", "type", "media_asset_id", "media_type", "format"]),
    ]

    stored.parts = [
        {**row, "filename": "legacy.jpg", "original_size_bytes": 42} if row in media_rows else row
        for row in stored.parts
    ]
    await db_session.flush()
    db_session.expire(stored)
    readback = await message_repo.get_message_by_id(message_id)
    assert readback is not None
    for part in readback.parts:
        dumped = part.model_dump(mode="json")
        assert "filename" not in dumped or part.type == ContentPartType.TEXT_ATTACHMENT
        assert "original_size_bytes" not in dumped


@pytest.mark.asyncio
async def test_part_metadata_query_is_owner_scoped_deduplicated_and_chunked(db_session: AsyncSession) -> None:
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)
    owner_id = await create_test_user(db_session)
    other_owner_id = await create_test_user(db_session)
    named = await _create_asset(
        media_repo, owner_id, purpose=MediaPurpose.VISION, original_filename="named.jpg", now=now
    )
    unnamed = await _create_asset(media_repo, owner_id, purpose=MediaPurpose.VISION, original_filename=None, now=now)
    foreign = await _create_asset(
        media_repo, other_owner_id, purpose=MediaPurpose.AUDIO, original_filename="foreign.wav", now=now
    )
    absent = uuid.uuid4()
    filler = [uuid.uuid4() for _ in range(600)]

    metadata = await media_repo.get_part_metadata_by_ids(
        owner_id, [named.id, named.id, unnamed.id, foreign.id, absent, *filler]
    )

    assert metadata == {
        named.id: MediaAssetPartMetadata(filename="named.jpg", original_size_bytes=10),
        unnamed.id: MediaAssetPartMetadata(filename=None, original_size_bytes=10),
    }
    assert await media_repo.get_part_metadata_by_ids(owner_id, []) == {}


@pytest.mark.asyncio
async def test_saved_message_round_trips_through_response_edit_and_resave(db_session: AsyncSession) -> None:
    """Save -> read -> response (asset metadata) -> reference-only save projection -> resave."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Round trip", created_at=now, last_activity=now)
    )
    asset = await _create_asset(
        media_repo, user_id, purpose=MediaPurpose.VISION, original_filename="photo-from-asset.jpg", now=now
    )
    first_id = uuid.uuid4()
    first = build_test_message(
        first_id, session_id, user_id, role=DomainMessageRole.USER, content="original", created_at=now
    )
    first.parts.append(ImagePart(type=ContentPartType.IMAGE, media_asset_id=asset.id, media_type="image/avif"))
    await message_repo.add_session_message(session_id, first)

    readback = await message_repo.get_message_by_id(first_id)
    assert readback is not None
    metadata = await media_repo.get_part_metadata_by_ids(user_id, [asset.id])
    response = await build_chat_message_response(readback, metadata)
    image_response = next(part for part in response.parts if isinstance(part, ImagePartResponse))
    assert (image_response.filename, image_response.original_size_bytes) == ("photo-from-asset.jpg", 10)

    edit_request = SaveChatMessageRequest.model_validate(
        {
            "role": "user",
            "parts": [
                {"type": "text", "text": "edited"},
                {
                    "type": "image",
                    "media_type": image_response.media_type,
                    "media_asset_id": str(image_response.media_asset_id),
                },
            ],
        }
    )
    (edited,) = build_domain_messages([edit_request])
    edited_id = uuid.uuid4()
    edited = edited.model_copy(
        update={"id": edited_id, "session_id": session_id, "user_id": user_id, "created_at": now}
    )
    await message_repo.add_session_message(session_id, edited)

    resaved = await message_repo.get_message_by_id(edited_id)
    assert resaved is not None
    assert [part.model_dump(mode="json", exclude={"id"}) for part in resaved.parts if part.type == "image"] == [
        {
            "type": "image",
            "media_type": "image/avif",
            "media_asset_id": str(asset.id),
            "quality_hint": None,
        }
    ]
