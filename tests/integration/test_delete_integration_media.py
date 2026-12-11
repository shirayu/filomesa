"""Integration test for media cleanups on deletion (messages, sessions, users)."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder, UploadPurpose
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.chat.delete_chat_message import DeleteChatMessageUseCase, DeleteChatMessageUseCaseRequest
from filomesa.usecase.chat.delete_chat_session import DeleteChatSessionUseCase, DeleteChatSessionUseCaseRequest
from filomesa.usecase.media.orphan_asset_cleanup import (
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseRequest,
)
from filomesa.usecase.user.delete import DeleteUserUseCase, DeleteUserUseCaseRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.settled_graph_test_support import add_selected_settlement


@pytest.fixture
def local_storage() -> FakeMediaStorage:
    """Provide an isolated media storage fake."""
    return FakeMediaStorage()


@pytest.mark.asyncio
async def test_delete_message_cleans_up_media(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Verify that deleting a chat message's last-referencing message claims and deletes its asset."""
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    session = InfraChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.commit()

    msg_id = uuid.uuid4()
    part_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    msg_path = MediaKeyBuilder.message(user_id, msg_id, part_id, "resized", "jpg")
    gen_path = MediaKeyBuilder.generated(user_id, msg_id, part_id, "resized", "jpg")
    await local_storage.put(msg_path, io.BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())
    await local_storage.put(gen_path, io.BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())

    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="message.jpg",
            source_size_bytes=4,
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=msg_path.to_wire_value(),
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.RESIZED,
            storage_key=gen_path.to_wire_value(),
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    await db_session.flush()

    message = InfraChatMessage(
        id=msg_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "image", "media_type": "image/jpeg", "media_asset_id": str(asset_id), "id": str(part_id)}],
        text_content="",
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    db_session.add(message)
    db_session.add(
        ChatMessageMediaAssetModel(
            chat_message_id=msg_id,
            part_id=part_id,
            media_asset_id=asset_id,
        )
    )
    await db_session.flush()
    await add_selected_settlement(
        db_session,
        session_id=session_id,
        selected_message_id=msg_id,
    )
    await db_session.commit()

    uow = create_runtime_write_uow(lambda: db_session)
    usecase = DeleteChatMessageUseCase(uow, local_storage)

    request = DeleteChatMessageUseCaseRequest(
        session_id=session_id,
        message_id=msg_id,
        user_id=user_id,
        expected_revision=1,
    )
    await usecase.execute(request)

    # The default system policy is delayed and DeleteChatMessageUseCase already ran
    # the immediate fast path (a no-op under the default policy), so the asset is
    # still unclaimed here. Switch to immediate before running the scheduled pass so
    # this test exercises the DB-driven claim/delete path deterministically.
    async with uow:
        await uow.system_config.upsert(
            SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
        )
        await uow.commit()

    cleanup_usecase = CleanupOrphanedMediaAssetsUseCase(uow, local_storage)
    result = await cleanup_usecase.execute(
        CleanupOrphanedMediaAssetsUseCaseRequest(candidate_page_limit=10, claim_batch_limit=10, claim_retry_seconds=60)
    )
    assert result.deleted_count == 1

    assert not local_storage.contains(msg_path)
    assert not local_storage.contains(gen_path)


@pytest.mark.asyncio
async def test_delete_session_cleans_up_all_messages_media(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Verify that deleting a session deletes media for all messages in the session."""
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    session = InfraChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.commit()

    msg_id = uuid.uuid4()
    part_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    msg_path = MediaKeyBuilder.message(user_id, msg_id, part_id, "resized", "jpg")
    await local_storage.put(msg_path, io.BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())

    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="session.jpg",
            source_size_bytes=4,
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=msg_path.to_wire_value(),
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    await db_session.flush()

    message = InfraChatMessage(
        id=msg_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "image", "media_type": "image/jpeg", "media_asset_id": str(asset_id), "id": str(part_id)}],
        text_content="",
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    db_session.add(message)
    db_session.add(
        ChatMessageMediaAssetModel(
            chat_message_id=msg_id,
            part_id=part_id,
            media_asset_id=asset_id,
        )
    )
    await db_session.commit()

    uow = create_runtime_write_uow(lambda: db_session)
    usecase = DeleteChatSessionUseCase(uow, local_storage)

    request = DeleteChatSessionUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        expected_revision=1,
    )
    await usecase.execute(request)

    # The message link is gone, so mark_unreferenced_assets recorded unreferenced_since
    # inside the same delete transaction. The scheduled DB-driven cleanup pass claims
    # and deletes it once the effective policy admits it now.
    persisted_asset = await db_session.get(MediaAssetModel, asset_id)
    assert persisted_asset is not None
    assert persisted_asset.unreferenced_since is not None

    async with uow:
        await uow.system_config.upsert(
            SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
        )
        await uow.commit()

    cleanup_usecase = CleanupOrphanedMediaAssetsUseCase(uow, local_storage)
    result = await cleanup_usecase.execute(
        CleanupOrphanedMediaAssetsUseCaseRequest(candidate_page_limit=10, claim_batch_limit=10, claim_retry_seconds=60)
    )
    assert result.deleted_count == 1

    assert not local_storage.contains(msg_path)
    assert await db_session.get(MediaAssetModel, asset_id) is None


@pytest.mark.asyncio
async def test_delete_message_immediate_policy_deletes_unreferenced_variants_but_preserves_shared_variants(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Immediate cleanup runs after commit and does not delete a still-referenced asset.

    Once the asset loses its last message link (message_b deleted), the post-commit
    immediate fast path claims and deletes it for real via the DB-driven claim/delete
    primitive, so no row survives to observe an intermediate unreferenced_since state.
    """
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    db_session.add(
        InfraChatSession(
            id=session_id,
            user_id=user_id,
            title="Immediate cleanup",
            created_at=now,
            last_activity=now,
        )
    )
    await db_session.flush()

    asset_id = uuid.uuid4()
    message_a_id = uuid.uuid4()
    message_b_id = uuid.uuid4()
    part_a_id = uuid.uuid4()
    part_b_id = uuid.uuid4()
    shared_key = MediaKeyBuilder.message(user_id, message_a_id, part_a_id, "original", "jpg")
    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="shared.jpg",
            source_size_bytes=4,
            created_at=now,
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=shared_key.to_wire_value(),
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    await db_session.flush()
    for message_id, part_id in ((message_a_id, part_a_id), (message_b_id, part_b_id)):
        db_session.add(
            InfraChatMessage(
                id=message_id,
                session_id=session_id,
                user_id=user_id,
                role=MessageRole.USER,
                parts=[
                    {
                        "type": "image",
                        "media_type": "image/jpeg",
                        "media_asset_id": str(asset_id),
                        "id": str(part_id),
                    }
                ],
                text_content="",
                created_at=now,
            )
        )
    await db_session.flush()
    for message_id, part_id in ((message_a_id, part_a_id), (message_b_id, part_b_id)):
        db_session.add(
            ChatMessageMediaAssetModel(
                chat_message_id=message_id,
                part_id=part_id,
                media_asset_id=asset_id,
            )
        )
    await db_session.flush()
    await add_selected_settlement(db_session, session_id=session_id, selected_message_id=message_a_id)
    await db_session.commit()
    await local_storage.put(shared_key, io.BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())

    uow = create_runtime_write_uow(lambda: db_session)
    async with uow:
        await uow.system_config.upsert(
            SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
        )
        await uow.commit()
    usecase = DeleteChatMessageUseCase(uow, local_storage)

    await usecase.execute(
        DeleteChatMessageUseCaseRequest(
            session_id=session_id,
            message_id=message_a_id,
            user_id=user_id,
            expected_revision=1,
        )
    )

    assert local_storage.contains(shared_key)

    await usecase.execute(
        DeleteChatMessageUseCaseRequest(
            session_id=session_id,
            message_id=message_b_id,
            user_id=user_id,
            expected_revision=2,
        )
    )

    assert not local_storage.contains(shared_key)
    persisted_asset = await db_session.get(MediaAssetModel, asset_id)
    assert persisted_asset is None


@pytest.mark.asyncio
async def test_delete_user_cleans_up_entire_storage(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Verify that deleting a user deletes the entire media/{user_id}/ storage namespace."""
    user_id = await create_test_user(db_session)

    # Write objects under pending/, messages/ and generated/
    paths = [
        MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, uuid.uuid4(), "original", "jpg"),
        MediaKeyBuilder.message(user_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg"),
        MediaKeyBuilder.generated(user_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg"),
    ]
    for p in paths:
        await local_storage.put(p, io.BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())

    uow = create_runtime_write_uow(lambda: db_session)
    password_hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        password_service = PasswordDomainService(PasswordSecurityService(), password_hasher)
        usecase = DeleteUserUseCase(uow, password_service, local_storage)

        request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4())
        await usecase.execute(request)
    finally:
        password_hasher.close()

    # Verify S3 root for user is deleted
    assert not local_storage.contains_prefix(MediaKeyBuilder.user_prefix(user_id))
