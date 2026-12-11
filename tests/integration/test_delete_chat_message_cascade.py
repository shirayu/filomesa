"""Integration test for cascade deletion of chat messages.

This test verifies that deleting a message also deletes all its descendants
in the message tree, using actual database operations.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.usecase.chat.delete_chat_message import (
    DeleteChatMessageUseCase,
    DeleteChatMessageUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.settled_graph_test_support import add_selected_settlement
from tests.integration.test_helpers import create_flushed_test_user


@pytest.mark.asyncio
async def test_delete_message_with_descendants_cascade(db_session: AsyncSession) -> None:
    """Test that deleting a message cascades to all descendants.

    Creates a message tree:
        msg1 (user)
        └── msg2 (assistant)
            ├── msg3 (user)
            │   └── msg4 (assistant)
            └── msg5 (user)
                └── msg6 (assistant)

    Deleting msg2 should also delete msg3, msg4, msg5, msg6 but keep msg1.
    """
    # Setup
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()

    # Create session
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    infra_session = InfraChatSession.model_validate(session)
    db_session.add(infra_session)
    await db_session.commit()

    # Create message tree
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    msg3_id = uuid.uuid4()
    msg4_id = uuid.uuid4()
    msg5_id = uuid.uuid4()
    msg6_id = uuid.uuid4()

    def _msg(msg_id: uuid.UUID, text: str, parent: uuid.UUID | None, role: MessageRole) -> InfraChatMessage:
        return InfraChatMessage(
            id=msg_id,
            session_id=session_id,
            user_id=user_id,
            role=role,
            parts=[{"type": "text", "text": text}],
            text_content=text,
            parent_chat_message_id=parent,
            created_at=datetime.now(UTC),
        )

    messages = [
        _msg(msg1_id, "Message 1", None, MessageRole.USER),
        _msg(msg2_id, "Message 2", msg1_id, MessageRole.ASSISTANT),
        _msg(msg3_id, "Message 3", msg2_id, MessageRole.USER),
        _msg(msg4_id, "Message 4", msg3_id, MessageRole.ASSISTANT),
        _msg(msg5_id, "Message 5", msg2_id, MessageRole.USER),
        _msg(msg6_id, "Message 6", msg5_id, MessageRole.ASSISTANT),
    ]

    for msg in messages:
        db_session.add(msg)
    await db_session.flush()
    await add_selected_settlement(
        db_session,
        session_id=session_id,
        selected_message_id=msg6_id,
    )
    await db_session.commit()

    # Verify all messages exist
    result = await db_session.execute(select(InfraChatMessage).where(InfraChatMessage.session_id == session_id))
    all_messages = result.scalars().all()
    assert len(all_messages) == 6

    # Execute deletion via UseCase
    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    use_case = DeleteChatMessageUseCase(uow=uow, storage=mock_storage)

    request = DeleteChatMessageUseCaseRequest(
        session_id=session_id,
        message_id=msg2_id,
        user_id=user_id,
        expected_revision=1,
    )

    response = await use_case.execute(request)

    # Verify response
    assert response.deleted_message_id == msg2_id
    assert response.deleted_descendant_count == 4  # msg3, msg4, msg5, msg6

    # Verify database state - only msg1 should remain
    result = await db_session.execute(select(InfraChatMessage).where(InfraChatMessage.session_id == session_id))
    remaining_messages = result.scalars().all()
    assert len(remaining_messages) == 1
    assert remaining_messages[0].id == msg1_id


@pytest.mark.asyncio
async def test_remove_session_message_deletes_descendants_but_keeps_source_siblings(db_session: AsyncSession) -> None:
    """Deleting a source branch removes descendants while preserving sibling continuation candidates."""
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Continuation delete scope",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    parent_user_id = uuid.uuid4()
    source_assistant_id = uuid.uuid4()
    source_child_id = uuid.uuid4()
    sibling_assistant_id = uuid.uuid4()

    def _msg(msg_id: uuid.UUID, text: str, parent: uuid.UUID | None, role: MessageRole) -> InfraChatMessage:
        return InfraChatMessage(
            id=msg_id,
            session_id=session_id,
            user_id=user_id,
            role=role,
            parts=[{"type": "text", "text": text}],
            text_content=text,
            parent_chat_message_id=parent,
            created_at=datetime.now(UTC),
        )

    db_session.add(_msg(parent_user_id, "Question", None, MessageRole.USER))
    db_session.add(_msg(source_assistant_id, "Source", parent_user_id, MessageRole.ASSISTANT))
    db_session.add(_msg(source_child_id, "Descendant", source_assistant_id, MessageRole.USER))
    db_session.add(_msg(sibling_assistant_id, "Sibling continuation", parent_user_id, MessageRole.ASSISTANT))
    await db_session.commit()

    repo = ChatMessageRepositoryImpl(db_session)
    deleted = await repo.remove_session_message(session_id, source_assistant_id)

    assert deleted is True
    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    remaining_ids = set(result.scalars().all())
    assert parent_user_id in remaining_ids
    assert sibling_assistant_id in remaining_ids
    assert source_assistant_id not in remaining_ids
    assert source_child_id not in remaining_ids


@pytest.mark.asyncio
async def test_delete_message_no_descendants(db_session: AsyncSession) -> None:
    """Test deleting a leaf message with no descendants."""
    # Setup
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()

    # Create session
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    infra_session = InfraChatSession.model_validate(session)
    db_session.add(infra_session)
    await db_session.commit()

    # Create single message
    msg_id = uuid.uuid4()
    message = InfraChatMessage(
        id=msg_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[{"type": "text", "text": "Single message"}],
        text_content="Single message",
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    db_session.add(message)
    await db_session.flush()
    await add_selected_settlement(
        db_session,
        session_id=session_id,
        selected_message_id=msg_id,
    )
    await db_session.commit()

    # Execute deletion
    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    use_case = DeleteChatMessageUseCase(uow=uow, storage=mock_storage)

    request = DeleteChatMessageUseCaseRequest(
        session_id=session_id,
        message_id=msg_id,
        user_id=user_id,
        expected_revision=1,
    )

    response = await use_case.execute(request)

    # Verify response
    assert response.deleted_message_id == msg_id
    assert response.deleted_descendant_count == 0

    # Verify database state - no messages should remain for this session
    result = await db_session.execute(select(InfraChatMessage).where(InfraChatMessage.session_id == session_id))
    remaining_messages = result.scalars().all()
    assert len(remaining_messages) == 0


@pytest.mark.asyncio
async def test_get_descendant_message_ids(db_session: AsyncSession) -> None:
    """Test the get_descendant_message_ids method directly."""
    # Setup
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()

    # Create session
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    infra_session = InfraChatSession.model_validate(session)
    db_session.add(infra_session)
    await db_session.commit()

    # Create message tree
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    msg3_id = uuid.uuid4()

    messages = [
        InfraChatMessage(
            id=msg1_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[{"type": "text", "text": "Parent"}],
            text_content="Parent",
            parent_chat_message_id=None,
            created_at=datetime.now(UTC),
        ),
        InfraChatMessage(
            id=msg2_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[{"type": "text", "text": "Child"}],
            text_content="Child",
            parent_chat_message_id=msg1_id,
            created_at=datetime.now(UTC),
        ),
        InfraChatMessage(
            id=msg3_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[{"type": "text", "text": "Grandchild"}],
            text_content="Grandchild",
            parent_chat_message_id=msg2_id,
            created_at=datetime.now(UTC),
        ),
    ]

    for msg in messages:
        db_session.add(msg)
    await db_session.commit()

    # Test get_descendant_message_ids
    repo = ChatMessageRepositoryImpl(db_session)
    descendants = await repo.get_descendant_message_ids(session_id, msg1_id)

    # Verify descendants
    assert len(descendants) == 2
    assert msg2_id in descendants
    assert msg3_id in descendants
    assert msg1_id not in descendants  # Parent should not be in descendants
