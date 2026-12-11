"""Attachment fault-injection integration coverage across save and cleanup."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase, SaveChatMessagesUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaUseCase
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


@pytest.mark.asyncio
async def test_saved_attachment_is_not_removed_by_late_pending_cleanup(db_session: AsyncSession) -> None:
    user_id = await create_test_user(db_session)
    message_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    part_id = uuid.uuid4()
    now = datetime.now(UTC)
    storage = FakeMediaStorage()

    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.TEMPORARY,
            original_filename="photo.png",
            source_size_bytes=128,
            created_at=now,
            expires_at=now + timedelta(minutes=15),
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=f"media/{user_id}/{asset_id}/original.avif",
            content_type="image/avif",
            size_bytes=128,
            image_properties={"width": 16, "height": 16},
        )
    )
    await db_session.commit()

    def uow_factory() -> AsyncSession:
        return db_session

    save_usecase = SaveChatMessagesUseCase(
        unit_of_work=create_runtime_write_uow(uow_factory),
        storage=storage,
        media_settings=MediaSettings(),
    )
    save_response = await save_usecase.execute(
        SaveChatMessagesUseCaseRequest(
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=None,
            session_title="Attachment fault injection",
            messages=[
                ChatMessage(
                    id=message_id,
                    role=MessageRole.USER,
                    parts=[
                        TextPart(type=ContentPartType.TEXT, text="keep this image"),
                        ImagePart(
                            id=part_id,
                            type=ContentPartType.IMAGE,
                            media_type="image/avif",
                            media_asset_id=asset_id,
                        ),
                    ],
                    created_at=now,
                )
            ],
        )
    )

    session_id = save_response.session.id
    assert session_id is not None
    saved_asset = await db_session.get(MediaAssetModel, asset_id)
    assert saved_asset is not None
    assert saved_asset.state == MediaAssetState.PERSISTENT
    assert saved_asset.expires_at is None

    cleanup_result = await DeletePendingMediaUseCase(storage, create_runtime_write_uow(uow_factory)).execute(
        user_id=user_id,
        media_asset_ids=[asset_id],
    )

    assert cleanup_result.deleted_asset_ids == ()
    protected_asset = await db_session.get(MediaAssetModel, asset_id)
    assert protected_asset is not None
    assert protected_asset.state == MediaAssetState.PERSISTENT
    reference = (
        await db_session.execute(
            select(ChatMessageMediaAssetModel).where(
                ChatMessageMediaAssetModel.chat_message_id == message_id,
                ChatMessageMediaAssetModel.media_asset_id == asset_id,
                ChatMessageMediaAssetModel.part_id == part_id,
            )
        )
    ).scalar_one_or_none()
    assert reference is not None
