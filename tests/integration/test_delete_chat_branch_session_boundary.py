"""Session-boundary coverage for branch delete descendant traversal."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.media_models import (
    ChatMessageMediaAssetModel,
    MediaAssetModel,
    MediaVariantModel,
)
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.settled_graph_test_support import add_selected_settlement
from tests.integration.test_helpers import create_flushed_test_user


@pytest.mark.asyncio
async def test_branch_delete_does_not_cross_session_boundary(db_session: AsyncSession) -> None:
    """A branch delete in session A must not traverse into or remove session B's message.

    Session A:
        root_a (user, session=A)
        |-- child_a (assistant, session=A)

    Session B:
        root_b (assistant, session=B, parent=root_a.id)  # cross-session parent

    Deleting root_a's branch in session A must remove only root_a and child_a,
    leave root_b (and session B's revision) untouched.
    """
    user_id: UserId = await create_flushed_test_user(db_session)
    session_a_id = uuid.uuid4()
    session_b_id = uuid.uuid4()

    session_a = ChatSession(
        id=session_a_id,
        user_id=user_id,
        title="Session A",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    session_b = ChatSession(
        id=session_b_id,
        user_id=user_id,
        title="Session B",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session_a))
    db_session.add(InfraChatSession.model_validate(session_b))
    await db_session.commit()

    root_a_id = uuid.uuid4()
    child_a_id = uuid.uuid4()
    root_b_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    part_id = uuid.uuid4()
    asset_key = MediaKeyBuilder.message(user_id, child_a_id, part_id, "original", "jpg")

    db_session.add(
        MediaAssetModel(
            id=asset_id,
            owner_user_id=user_id,
            source=MediaSource.UPLOAD,
            purpose=MediaPurpose.VISION,
            processing_source=MediaProcessingSource.RAW,
            state=MediaAssetState.PERSISTENT,
            original_filename="branch.jpg",
            source_size_bytes=4,
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        MediaVariantModel(
            media_asset_id=asset_id,
            purpose=MediaPurpose.VISION,
            kind=MediaVariantKind.ORIGINAL,
            storage_key=asset_key.to_wire_value(),
            content_type="image/jpeg",
            size_bytes=4,
        )
    )
    await db_session.flush()

    db_session.add(
        InfraChatMessage(
            id=root_a_id,
            session_id=session_a_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[{"type": "text", "text": "root_a"}],
            text_content="root_a",
            parent_chat_message_id=None,
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        InfraChatMessage(
            id=child_a_id,
            session_id=session_a_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[
                {
                    "type": "image",
                    "media_type": "image/jpeg",
                    "media_asset_id": str(asset_id),
                    "id": str(part_id),
                }
            ],
            text_content="child_a",
            parent_chat_message_id=root_a_id,
            created_at=datetime.now(UTC),
        )
    )
    db_session.add(
        InfraChatMessage(
            id=root_b_id,
            session_id=session_b_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[{"type": "text", "text": "root_b"}],
            text_content="root_b",
            parent_chat_message_id=root_a_id,  # cross-session parent
            created_at=datetime.now(UTC),
        )
    )
    await db_session.flush()
    db_session.add(
        ChatMessageMediaAssetModel(
            chat_message_id=child_a_id,
            part_id=part_id,
            media_asset_id=asset_id,
        )
    )
    await db_session.flush()
    await add_selected_settlement(
        db_session,
        session_id=session_a_id,
        selected_message_id=child_a_id,
    )
    await add_selected_settlement(
        db_session,
        session_id=session_b_id,
        selected_message_id=root_b_id,
    )
    await db_session.commit()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    use_case = DeleteChatMessagesUseCase(uow=uow)

    request = DeleteChatMessagesUseCaseRequest(
        session_id=session_a_id,
        target_message_id=root_a_id,
        user_id=user_id,
        expected_revision=1,
    )

    await use_case.execute(request)

    remaining_a = await db_session.execute(
        select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_a_id)
    )
    assert set(remaining_a.scalars().all()) == set()

    remaining_b = await db_session.execute(
        select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_b_id)
    )
    assert set(remaining_b.scalars().all()) == {root_b_id}

    session_b_row = await db_session.execute(
        select(InfraChatSession.revision).where(InfraChatSession.id == session_b_id)
    )
    assert session_b_row.scalar_one() == 1

    persisted_asset = await db_session.get(MediaAssetModel, asset_id)
    assert persisted_asset is not None
    assert persisted_asset.unreferenced_since is not None
