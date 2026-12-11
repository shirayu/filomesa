"""Integration tests for ChatMessageRepositoryImpl.remove_session_messages (batch branch delete).

Split out from test_delete_chat_message_cascade.py to keep each file focused on one
delete-path responsibility and within the backend test line-count limit.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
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
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.settled_graph_test_support import add_selected_settlement
from tests.integration.test_helpers import create_flushed_test_user

BRANCH_SELECTION_CASE_ID = "branch-delete-selected-descendant"


def _msg(
    msg_id: uuid.UUID,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    text: str,
    parent: uuid.UUID | None,
    role: MessageRole,
) -> InfraChatMessage:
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


@pytest.mark.asyncio
async def test_remove_session_messages_batches_descendant_traversal_for_multiple_roots(
    db_session: AsyncSession,
) -> None:
    """Three multi-level roots use one recursive descendant query and keep the delete plan stable."""
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Batched descendant traversal",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    parent_id = uuid.uuid4()
    root_ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    child_ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    grandchild_ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    survivor_id = uuid.uuid4()

    db_session.add(_msg(parent_id, session_id, user_id, "Parent", None, MessageRole.USER))
    for index, (root_id, child_id, grandchild_id) in enumerate(zip(root_ids, child_ids, grandchild_ids, strict=True)):
        db_session.add(_msg(root_id, session_id, user_id, f"Root {index}", parent_id, MessageRole.ASSISTANT))
        db_session.add(_msg(child_id, session_id, user_id, f"Child {index}", root_id, MessageRole.USER))
        db_session.add(
            _msg(
                grandchild_id,
                session_id,
                user_id,
                f"Grandchild {index}",
                child_id,
                MessageRole.ASSISTANT,
            )
        )
    db_session.add(_msg(survivor_id, session_id, user_id, "Survivor", parent_id, MessageRole.ASSISTANT))
    await db_session.commit()

    descendant_query_count = 0

    def count_descendant_queries(
        _connection: Any,
        _cursor: Any,
        statement: str,
        _parameters: Any,
        _context: Any,
        _executemany: bool,
    ) -> None:
        nonlocal descendant_query_count
        if "WITH RECURSIVE descendants" in statement:
            descendant_query_count += 1

    assert isinstance(db_session.bind, AsyncConnection)
    sync_connection = db_session.bind.sync_connection
    assert sync_connection is not None
    event.listen(sync_connection, "before_cursor_execute", count_descendant_queries)
    try:
        repo = ChatMessageRepositoryImpl(db_session)
        deleted_graph = await repo.remove_session_messages(session_id, root_ids)
    finally:
        event.remove(sync_connection, "before_cursor_execute", count_descendant_queries)

    assert descendant_query_count == 1
    assert deleted_graph.root_message_ids == root_ids
    assert deleted_graph.descendant_message_ids == (
        grandchild_ids[0],
        child_ids[0],
        grandchild_ids[1],
        child_ids[1],
        grandchild_ids[2],
        child_ids[2],
    )

    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    assert set(result.scalars().all()) == {parent_id, survivor_id}


@pytest.mark.asyncio
async def test_remove_session_messages_deletes_every_requested_branch_and_descendants(
    db_session: AsyncSession,
) -> None:
    """Batch removal deletes every requested sibling branch and its own descendants in one call.

    Creates a message tree:
        parent (user)
        ├── sibling_a (assistant)
        │   └── sibling_a_child (user)
        ├── sibling_b (assistant)
        └── sibling_c (assistant)   <- not requested, must survive

    Removing [sibling_a, sibling_b] should delete sibling_a, sibling_a_child, sibling_b,
    but keep parent and sibling_c untouched.
    """
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Batch branch delete",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    parent_id = uuid.uuid4()
    sibling_a_id = uuid.uuid4()
    sibling_a_child_id = uuid.uuid4()
    sibling_b_id = uuid.uuid4()
    sibling_c_id = uuid.uuid4()

    db_session.add(_msg(parent_id, session_id, user_id, "Parent", None, MessageRole.USER))
    db_session.add(_msg(sibling_a_id, session_id, user_id, "Sibling A", parent_id, MessageRole.ASSISTANT))
    db_session.add(_msg(sibling_a_child_id, session_id, user_id, "Sibling A child", sibling_a_id, MessageRole.USER))
    db_session.add(_msg(sibling_b_id, session_id, user_id, "Sibling B", parent_id, MessageRole.ASSISTANT))
    db_session.add(_msg(sibling_c_id, session_id, user_id, "Sibling C", parent_id, MessageRole.ASSISTANT))
    await db_session.commit()

    repo = ChatMessageRepositoryImpl(db_session)
    deleted_graph = await repo.remove_session_messages(session_id, (sibling_a_id, sibling_b_id))

    assert deleted_graph.root_message_ids == (sibling_a_id, sibling_b_id)
    assert deleted_graph.descendant_message_ids == (sibling_a_child_id,)

    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    remaining_ids = set(result.scalars().all())
    assert remaining_ids == {parent_id, sibling_c_id}


@pytest.mark.asyncio
async def test_delete_chat_messages_batch_use_case_atomic_via_api(db_session: AsyncSession) -> None:
    """DeleteChatMessagesUseCase deletes every requested sibling and bumps the revision once."""
    assert BRANCH_SELECTION_CASE_ID == "branch-delete-selected-descendant"
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Batch branch delete usecase",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    parent_id = uuid.uuid4()
    sibling_a_id = uuid.uuid4()
    sibling_b_id = uuid.uuid4()

    db_session.add(_msg(parent_id, session_id, user_id, "Parent", None, MessageRole.USER))
    db_session.add(_msg(sibling_a_id, session_id, user_id, "Sibling A", parent_id, MessageRole.ASSISTANT))
    db_session.add(_msg(sibling_b_id, session_id, user_id, "Sibling B", parent_id, MessageRole.ASSISTANT))
    await db_session.flush()
    await add_selected_settlement(
        db_session,
        session_id=session_id,
        selected_message_id=sibling_b_id,
        generation=5,
    )
    await db_session.commit()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    use_case = DeleteChatMessagesUseCase(uow=uow)

    request = DeleteChatMessagesUseCaseRequest(
        session_id=session_id,
        target_message_id=sibling_a_id,
        user_id=user_id,
        expected_revision=1,
    )

    response = await use_case.execute(request)

    assert set(response.deleted_message_ids) == {sibling_a_id, sibling_b_id}
    assert response.deleted_descendant_count == 0
    assert response.session_revision == 2

    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    remaining_ids = set(result.scalars().all())
    assert remaining_ids == {parent_id}
    settlement_row = (
        await db_session.execute(
            text(
                "SELECT settled_revision, settlement_generation, selection_kind, selected_message_id::text "
                "FROM chat_session_settlements WHERE session_id = :session_id"
            ),
            {"session_id": session_id},
        )
    ).one()
    assert tuple(settlement_row) == (2, 6, "selected-leaf", str(parent_id))


@pytest.mark.asyncio
async def test_remove_session_messages_deduplicates_descendants_shared_across_requested_roots(
    db_session: AsyncSession,
) -> None:
    """When one requested root is an ancestor of another, their descendant sets overlap and must be deduplicated.

    Creates a message tree:
        root_a (user)
        └── root_b (assistant)     <- also requested as a root
            └── shared_grandchild (user)

    Requesting [root_a, root_b] must delete shared_grandchild exactly once even though it is
    discovered as a descendant of both root_a and root_b.
    """
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Overlapping descendant roots",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    root_a_id = uuid.uuid4()
    root_b_id = uuid.uuid4()
    shared_grandchild_id = uuid.uuid4()

    db_session.add(_msg(root_a_id, session_id, user_id, "Root A", None, MessageRole.USER))
    db_session.add(_msg(root_b_id, session_id, user_id, "Root B", root_a_id, MessageRole.ASSISTANT))
    db_session.add(_msg(shared_grandchild_id, session_id, user_id, "Shared grandchild", root_b_id, MessageRole.USER))
    await db_session.commit()

    repo = ChatMessageRepositoryImpl(db_session)
    deleted_graph = await repo.remove_session_messages(session_id, (root_a_id, root_b_id))

    assert deleted_graph.root_message_ids == (root_a_id, root_b_id)
    assert deleted_graph.descendant_message_ids == (shared_grandchild_id,)

    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    remaining_ids = set(result.scalars().all())
    assert remaining_ids == set()


@pytest.mark.asyncio
async def test_remove_session_messages_raises_when_a_delete_target_is_already_gone(
    db_session: AsyncSession,
) -> None:
    """A graph mutation that cannot delete every planned id fails closed instead of partially deleting."""
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Partial delete failure",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    parent_id = uuid.uuid4()
    sibling_a_id = uuid.uuid4()
    sibling_b_id = uuid.uuid4()

    db_session.add(_msg(parent_id, session_id, user_id, "Parent", None, MessageRole.USER))
    db_session.add(_msg(sibling_a_id, session_id, user_id, "Sibling A", parent_id, MessageRole.ASSISTANT))
    db_session.add(_msg(sibling_b_id, session_id, user_id, "Sibling B", parent_id, MessageRole.ASSISTANT))
    await db_session.commit()

    # Simulate a concurrent removal of sibling_b between the caller's precondition check and
    # this graph mutation actually running: the row is gone before the delete loop reaches it.
    concurrent_removal = await db_session.execute(select(InfraChatMessage).where(InfraChatMessage.id == sibling_b_id))
    await db_session.delete(concurrent_removal.scalar_one())
    await db_session.flush()

    repo = ChatMessageRepositoryImpl(db_session)
    with pytest.raises(AppException) as exc_info:
        await repo.remove_session_messages(session_id, (sibling_a_id, sibling_b_id))

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_DELETE_FAILED


@pytest.mark.asyncio
async def test_remove_session_messages_with_no_ids_is_a_noop(
    db_session: AsyncSession,
) -> None:
    """An empty requested-id tuple deletes nothing and returns an empty graph."""
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Empty batch delete",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    survivor_id = uuid.uuid4()
    db_session.add(_msg(survivor_id, session_id, user_id, "Survivor", None, MessageRole.USER))
    await db_session.commit()

    repo = ChatMessageRepositoryImpl(db_session)
    deleted_graph = await repo.remove_session_messages(session_id, ())

    assert deleted_graph.root_message_ids == ()
    assert deleted_graph.descendant_message_ids == ()
    assert deleted_graph.media_keys == ()

    result = await db_session.execute(select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id))
    assert set(result.scalars().all()) == {survivor_id}


@pytest.mark.asyncio
async def test_remove_session_messages_deduplicates_media_key_shared_across_requested_messages(
    db_session: AsyncSession,
) -> None:
    """Two requested messages sharing one media asset must yield the storage key exactly once."""
    user_id: UserId = await create_flushed_test_user(db_session)
    session_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Shared media batch delete",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(InfraChatSession.model_validate(session))
    await db_session.commit()

    message_a_id = uuid.uuid4()
    message_b_id = uuid.uuid4()
    part_a_id = uuid.uuid4()
    part_b_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    shared_key = MediaKeyBuilder.message(user_id, message_a_id, part_a_id, "original", "jpg")

    db_session.add(_msg(message_a_id, session_id, user_id, "Message A", None, MessageRole.USER))
    db_session.add(_msg(message_b_id, session_id, user_id, "Message B", None, MessageRole.USER))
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
            created_at=datetime.now(UTC),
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
            ChatMessageMediaAssetModel(
                chat_message_id=message_id,
                part_id=part_id,
                media_asset_id=asset_id,
            )
        )
    await db_session.commit()

    repo = ChatMessageRepositoryImpl(db_session)
    deleted_graph = await repo.remove_session_messages(session_id, (message_a_id, message_b_id))

    assert deleted_graph.media_keys == (shared_key,)
