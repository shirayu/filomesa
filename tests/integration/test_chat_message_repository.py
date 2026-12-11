"""Tests for ChatMessageRepositoryImpl CRUD and error handling."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.errors.codes import MediaErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.media_asset import MediaAssetRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user
from tests.unit.stubs.message_factory import make_text_message


@pytest.mark.asyncio
async def test_save_message_after_rolled_back_nested_transaction(db_session: AsyncSession) -> None:
    """The session remains usable for further saves after a nested transaction rolls back."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Rollback recovery session",
            created_at=now,
            last_activity=now,
        )
    )

    await db_session.begin_nested()
    try:
        await message_repo.add_session_message(
            session_id,
            build_test_message(
                uuid.uuid4(),
                uuid.uuid4(),  # non-existent session_id triggers an FK violation
                user_id,
                role=DomainMessageRole.USER,
                content="Invalid message",
                created_at=now,
            ),
        )
        await db_session.commit()
    except Exception:  # noqa: BLE001
        await db_session.rollback()

    message_id = uuid.uuid4()
    saved_message = await message_repo.add_session_message(
        session_id,
        build_test_message(
            message_id,
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Message after rollback",
            created_at=now,
            model="gpt-4",
            total_tokens=25,
        ),
    )
    assert saved_message.id == message_id
    assert saved_message.text_content == "Message after rollback"


@pytest.mark.asyncio
async def test_message_metadata_continuation_and_edit_fields_round_trip(db_session: AsyncSession) -> None:
    """Test that continuation_source_message_id and edited_source_message_id are properly saved and restored."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    # Create a session first
    await session_repo.create_session(
        build_test_session(
            session_id,
            user_id,
            title="Test session",
            created_at=now,
            last_activity=now,
        )
    )

    # Create original message
    original_message_id = uuid.uuid4()
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            original_message_id,
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="Original message",
            created_at=now,
            model="gpt-4",
            total_tokens=10,
        ),
    )

    # Create continuation message
    continuation_message_id = uuid.uuid4()
    continuation_msg = build_test_message(
        continuation_message_id,
        session_id,
        user_id,
        role=DomainMessageRole.ASSISTANT,
        content="Continuation message",
        created_at=now,
        model="gpt-4",
        total_tokens=20,
    )
    continuation_msg.continuation_source_message_id = original_message_id
    saved_continuation = await message_repo.add_session_message(session_id, continuation_msg)

    # Create edited message
    edited_message_id = uuid.uuid4()
    edited_msg = build_test_message(
        edited_message_id,
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="Edited message",
        created_at=now,
        model="gpt-4",
        total_tokens=15,
    )
    edited_msg.edited_source_message_id = original_message_id
    saved_edited = await message_repo.add_session_message(session_id, edited_msg)

    # Verify continuation message round-trip
    assert saved_continuation.continuation_source_message_id == original_message_id
    assert saved_continuation.edited_source_message_id is None

    # Verify edited message round-trip
    assert saved_edited.edited_source_message_id == original_message_id
    assert saved_edited.continuation_source_message_id is None

    # Retrieve messages from database and verify persistence
    retrieved_continuation = await message_repo.get_message_by_id(continuation_message_id)
    assert retrieved_continuation is not None
    assert retrieved_continuation.continuation_source_message_id == original_message_id
    assert retrieved_continuation.edited_source_message_id is None

    retrieved_edited = await message_repo.get_message_by_id(edited_message_id)
    assert retrieved_edited is not None
    assert retrieved_edited.edited_source_message_id == original_message_id
    assert retrieved_edited.continuation_source_message_id is None


@pytest.mark.asyncio
async def test_get_message_by_id_invalid_uuid(db_session: AsyncSession) -> None:
    """Test get_message_by_id with invalid UUID returns None."""
    message_repo = ChatMessageRepositoryImpl(db_session)

    # Invalid UUID should return None instead of raising exception
    result = await message_repo.get_message_by_id("invalid-uuid")  # pyright: ignore[reportArgumentType]  # Testing invalid UUID handling
    assert result is None


@pytest.mark.asyncio
async def test_add_session_message_nonexistent_session(db_session: AsyncSession) -> None:
    """Test add_session_message raises error when session doesn't exist."""
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="Test message",
        created_at=now,
    )

    with pytest.raises(ValueError, match=f"Session with ID {session_id} not found"):
        await message_repo.add_session_message(session_id, message)


@pytest.mark.asyncio
async def test_save_message_internal_validation_errors(db_session: AsyncSession) -> None:
    """Test _save_message_internal raises errors for missing required fields."""
    message_repo = ChatMessageRepositoryImpl(db_session)

    # Test None message_id (explicitly pass id=None to bypass auto-generation in factory)
    msg_no_id = DomainChatMessage(
        id=None, role=DomainMessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="Test")]
    )
    with pytest.raises(ValueError, match="Message ID cannot be None"):
        await message_repo._save_message_internal(msg_no_id)

    # Test None session_id
    msg_no_session = make_text_message(DomainMessageRole.USER, "Test", message_id=uuid.uuid4())
    msg_no_session.created_at = datetime.now(UTC)
    msg_no_session.user_id = uuid.uuid4()
    with pytest.raises(ValueError, match="Session ID cannot be None"):
        await message_repo._save_message_internal(msg_no_session)

    # Test None user_id
    msg_no_user = make_text_message(DomainMessageRole.USER, "Test", message_id=uuid.uuid4(), session_id=uuid.uuid4())
    msg_no_user.created_at = datetime.now(UTC)
    with pytest.raises(ValueError, match="User ID cannot be None"):
        await message_repo._save_message_internal(msg_no_user)

    # Test None created_at
    msg_no_created_at = make_text_message(
        DomainMessageRole.USER,
        "Test",
        message_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )
    with pytest.raises(ValueError, match="Created at cannot be None"):
        await message_repo._save_message_internal(msg_no_created_at)


@pytest.mark.asyncio
async def test_save_message_with_invalid_assets(db_session: AsyncSession) -> None:
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    # Create a session
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Session 1", created_at=now, last_activity=now)
    )

    # 1. Asset not found
    non_existent_asset_id = uuid.uuid4()
    msg_invalid_asset = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="Test",
        created_at=now,
    )
    # Add ImagePart with non-existent asset
    msg_invalid_asset.parts.append(
        ImagePart(type=ContentPartType.IMAGE, media_asset_id=non_existent_asset_id, media_type="image/avif")
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg_invalid_asset)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # Helper function to create asset
    async def create_asset(
        owner_id: uuid.UUID, state: MediaAssetState, expires_at: datetime | None = None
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
            expires_at=expires_at,
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.VISION,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=MediaObjectKey(f"media/{owner_id}/{asset_id}/original.avif"),
                    content_type="image/avif",
                    size_bytes=8,
                    image_properties=ImageProperties(width=10, height=10),
                )
            ],
        )
        return await media_repo.create(asset)

    # 2. Owner mismatch
    other_user_id = await create_test_user(db_session)
    other_asset = await create_asset(other_user_id, MediaAssetState.TEMPORARY, expires_at=now + timedelta(hours=1))
    msg_other_owner = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="Test", created_at=now
    )
    msg_other_owner.parts.append(
        ImagePart(type=ContentPartType.IMAGE, media_asset_id=other_asset.id, media_type="image/avif")
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg_other_owner)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 3. Invalid State (DELETING)
    deleting_asset = await create_asset(user_id, MediaAssetState.DELETING, expires_at=None)
    msg_deleting_asset = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="Test", created_at=now
    )
    msg_deleting_asset.parts.append(
        ImagePart(type=ContentPartType.IMAGE, media_asset_id=deleting_asset.id, media_type="image/avif")
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg_deleting_asset)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 4. Expired Asset
    expired_asset = await create_asset(user_id, MediaAssetState.TEMPORARY, expires_at=now - timedelta(hours=1))
    msg_expired_asset = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="Test", created_at=now
    )
    msg_expired_asset.parts.append(
        ImagePart(type=ContentPartType.IMAGE, media_asset_id=expired_asset.id, media_type="image/avif")
    )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg_expired_asset)
    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    # 5. Payload too large (IMAGE_TOTAL_MAX_BYTES limit)
    from filomesa.domain.value_objects.media_constraints import IMAGE_TOTAL_MAX_BYTES

    single_size = int(IMAGE_TOTAL_MAX_BYTES / 4.1)

    msg_large_payload = build_test_message(
        uuid.uuid4(), session_id, user_id, role=DomainMessageRole.USER, content="Test", created_at=now
    )

    for i in range(5):
        asset_id = uuid.uuid4()
        asset = MediaAsset(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.TEMPORARY,
            original_filename=f"photo_{i}.jpg",
            source_size_bytes=single_size,
            created_at=now,
            expires_at=now + timedelta(hours=1),
            variants=[
                MediaVariant(
                    purpose=MediaPurpose.VISION,
                    kind=MediaVariantKind.ORIGINAL,
                    storage_key=MediaObjectKey(f"media/{user_id}/{asset_id}/original.avif"),
                    content_type="image/avif",
                    size_bytes=single_size,
                    image_properties=ImageProperties(width=10, height=10),
                )
            ],
        )
        await media_repo.create(asset)
        msg_large_payload.parts.append(
            ImagePart(type=ContentPartType.IMAGE, media_asset_id=asset.id, media_type="image/avif")
        )

    with pytest.raises(AppException) as exc_info:
        await message_repo.add_session_message(session_id, msg_large_payload)
    assert exc_info.value.error_code == MediaErrorCode.PAYLOAD_TOO_LARGE


@pytest.mark.asyncio
async def test_save_message_re_reference_clears_unreferenced_timestamp(db_session: AsyncSession) -> None:
    """Reusing a persistent asset clears cleanup scheduling in the save transaction."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    media_repo = MediaAssetRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    now = datetime.now(UTC)

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Re-reference", created_at=now, last_activity=now)
    )
    asset = MediaAsset(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="re-reference.jpg",
        source_size_bytes=10,
        created_at=now,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey(f"media/{user_id}/{asset_id}/original.avif"),
                content_type="image/avif",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    await media_repo.create(asset)
    db_asset = (await db_session.execute(select(MediaAssetModel).where(MediaAssetModel.id == asset_id))).scalar_one()
    db_asset.unreferenced_since = now
    await db_session.flush()

    message = build_test_message(
        uuid.uuid4(),
        session_id,
        user_id,
        role=DomainMessageRole.USER,
        content="reuse asset",
        created_at=now,
    )
    message.parts.append(
        ImagePart(
            type=ContentPartType.IMAGE,
            media_asset_id=asset_id,
            media_type="image/avif",
        )
    )
    await message_repo.add_session_message(session_id, message)

    assert db_asset.unreferenced_since is None
