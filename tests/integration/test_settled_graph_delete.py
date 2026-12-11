"""Real-database regressions for settlement-aware message graph deletion."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.durable_runtime_models import ChatSessionSettlementModel
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.delete_chat_message import DeleteChatMessageUseCase, DeleteChatMessageUseCaseRequest
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials, build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN

CASE_ID = "message-delete-selected-leaf"
STALE_CASE_ID = "branch-delete-stale-conflict-non-effect"
GRAPH_RACE_CASE_ID = "message-delete-same-revision-race"


@pytest.mark.asyncio
async def test_delete_selected_message_reselects_leaf_before_foreign_key_nullification(
    db_session: AsyncSession,
) -> None:
    """Deleting the selected leaf keeps settlement payload and revisions coherent."""
    assert CASE_ID == "message-delete-selected-leaf"
    now = datetime(2026, 1, 1, tzinfo=UTC)
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"user_{uuid.uuid4().hex[:8]}@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    assert user.id is not None
    user_id: UserId = user.id
    session_id = uuid.uuid4()
    db_session.add(
        InfraChatSession.model_validate(
            ChatSession(
                id=session_id,
                user_id=user_id,
                title="Selected leaf delete",
                created_at=now,
                last_activity=now,
            )
        )
    )
    await db_session.flush()

    root_id = uuid.uuid4()
    selected_id = uuid.uuid4()
    successor_id = uuid.uuid4()

    def message(
        message_id: uuid.UUID,
        parent_message_id: uuid.UUID | None,
        created_at: datetime,
    ) -> InfraChatMessage:
        return InfraChatMessage(
            id=message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[{"type": "text", "text": str(message_id)}],
            text_content=str(message_id),
            parent_chat_message_id=parent_message_id,
            created_at=created_at,
        )

    db_session.add(message(root_id, None, now))
    db_session.add(message(selected_id, root_id, now + timedelta(seconds=1)))
    db_session.add(message(successor_id, root_id, now + timedelta(seconds=2)))
    await db_session.flush()
    db_session.add(
        ChatSessionSettlementModel(
            session_id=session_id,
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=1,
            settlement_generation=7,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=selected_id,
        )
    )
    await db_session.commit()

    response = await DeleteChatMessageUseCase(
        uow=create_runtime_write_uow(lambda: db_session),
        storage=AsyncMock(spec=MediaStorageInterface),
    ).execute(
        DeleteChatMessageUseCaseRequest(
            session_id=session_id,
            message_id=selected_id,
            user_id=user_id,
            expected_revision=1,
        )
    )

    row = (
        await db_session.execute(
            text(
                "SELECT s.revision, h.status, h.settled_revision, h.settlement_generation, "
                "h.selection_kind, h.selected_message_id::text "
                "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                "WHERE s.id = :session_id"
            ),
            {"session_id": session_id},
        )
    ).one()
    remaining_ids = set(
        (
            await db_session.execute(
                text("SELECT id::text FROM chat_messages WHERE session_id = :session_id"),
                {"session_id": session_id},
            )
        ).scalars()
    )

    assert response.session_revision == 2
    assert tuple(row) == (2, "settled", 2, 8, "selected-leaf", str(successor_id))
    assert remaining_ids == {str(root_id), str(successor_id)}


@pytest.mark.asyncio
async def test_stale_branch_delete_preserves_graph_session_and_settlement(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """A stale production branch delete leaves every persisted surface unchanged."""
    assert STALE_CASE_ID == "branch-delete-stale-conflict-non-effect"
    now = datetime(2026, 1, 2, tzinfo=UTC)
    owner_engine = create_async_engine(isolated_database_url)
    runtime_engine = create_async_engine(database_identity_test_credentials.runtime_url(isolated_database_url))
    runtime_session_factory = async_sessionmaker(runtime_engine, expire_on_commit=False)
    try:
        async with async_sessionmaker(owner_engine, expire_on_commit=False)() as setup_session:
            await setup_session.execute(
                text("SELECT set_config('app.runtime_write_epoch_token', :epoch_token, false)"),
                {"epoch_token": TEST_RUNTIME_WRITE_TOKEN},
            )
            user = User(
                id=uuid.uuid4(),
                username=f"user_{uuid.uuid4().hex[:8]}",
                email=f"user_{uuid.uuid4().hex[:8]}@example.com",
                role=UserRole.USER,
                is_active=True,
            )
            setup_session.add(user)
            await setup_session.flush()
            assert user.id is not None
            user_id: UserId = user.id
            session_id = uuid.uuid4()
            setup_session.add(
                InfraChatSession.model_validate(
                    ChatSession(
                        id=session_id,
                        user_id=user_id,
                        title="Stale branch delete",
                        created_at=now,
                        last_activity=now,
                        revision=2,
                    )
                )
            )
            await setup_session.flush()

            root_id = uuid.uuid4()
            target_id = uuid.uuid4()
            selected_id = uuid.uuid4()

            def message(
                message_id: uuid.UUID,
                parent_message_id: uuid.UUID | None,
                created_at: datetime,
            ) -> InfraChatMessage:
                return InfraChatMessage(
                    id=message_id,
                    session_id=session_id,
                    user_id=user_id,
                    role=MessageRole.ASSISTANT,
                    parts=[{"type": "text", "text": str(message_id)}],
                    text_content=str(message_id),
                    parent_chat_message_id=parent_message_id,
                    created_at=created_at,
                )

            setup_session.add(message(root_id, None, now))
            setup_session.add(message(target_id, root_id, now + timedelta(seconds=1)))
            setup_session.add(message(selected_id, root_id, now + timedelta(seconds=2)))
            await setup_session.flush()
            setup_session.add(
                ChatSessionSettlementModel(
                    session_id=session_id,
                    status=RuntimeHistoryStatus.SETTLED,
                    settled_revision=2,
                    settlement_generation=11,
                    selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
                    selected_message_id=selected_id,
                )
            )
            await setup_session.commit()

        with pytest.raises(AppException) as exc_info:
            await DeleteChatMessagesUseCase(
                uow=create_runtime_write_uow(runtime_session_factory),
            ).execute(
                DeleteChatMessagesUseCaseRequest(
                    session_id=session_id,
                    target_message_id=target_id,
                    user_id=user_id,
                    expected_revision=1,
                )
            )

        assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

        async with async_sessionmaker(owner_engine, expire_on_commit=False)() as verify_session:
            persisted_state = (
                await verify_session.execute(
                    text(
                        "SELECT s.revision, h.status, h.settled_revision, h.settlement_generation, "
                        "h.selection_kind, h.selected_message_id::text "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "WHERE s.id = :session_id"
                    ),
                    {"session_id": session_id},
                )
            ).one()
            message_ids = set(
                (
                    await verify_session.execute(
                        text("SELECT id::text FROM chat_messages WHERE session_id = :session_id"),
                        {"session_id": session_id},
                    )
                ).scalars()
            )

        assert tuple(persisted_state) == (2, "settled", 2, 11, "selected-leaf", str(selected_id))
        assert message_ids == {str(root_id), str(target_id), str(selected_id)}
    finally:
        await runtime_engine.dispose()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_same_revision_message_deletes_commit_one_complete_graph_mutation(
    integration_database_url: str,
) -> None:
    """Concurrent graph deletes have one winner and no partial loser write."""
    assert GRAPH_RACE_CASE_ID == "message-delete-same-revision-race"
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        setup_uow = create_runtime_write_uow(sessions)
        async with setup_uow:
            user = await setup_uow.user.create_user(
                username=f"graph_race_{uuid.uuid4().hex[:8]}",
                email=f"graph_race_{uuid.uuid4().hex[:8]}@example.com",
                role=UserRole.USER,
            )
            assert user.id is not None
            user_id = user.id
            now = await setup_uow.durable_action.get_db_now()
            session_id: SessionId = uuid.uuid4()
            await setup_uow.chat_session_command.create_session(
                ChatSession(
                    id=session_id,
                    user_id=user_id,
                    title="Same revision graph race",
                    created_at=now,
                    last_activity=now,
                    metadata=ChatSessionMetadata(message_count=0, models_used=None),
                )
            )
            root_id: MessageId = uuid.uuid4()
            left_id: MessageId = uuid.uuid4()
            right_id: MessageId = uuid.uuid4()
            root = build_test_message(
                root_id,
                session_id,
                user_id,
                role=MessageRole.USER,
                content="question",
                created_at=now,
            )
            left = build_test_message(
                left_id,
                session_id,
                user_id,
                role=MessageRole.ASSISTANT,
                content="left answer",
                created_at=now,
            )
            left.parent_chat_message_id = root_id
            right = build_test_message(
                right_id,
                session_id,
                user_id,
                role=MessageRole.ASSISTANT,
                content="right answer",
                created_at=now,
            )
            right.parent_chat_message_id = root_id
            await setup_uow.chat_message_command.add_session_message(session_id, root)
            await setup_uow.chat_message_command.add_session_message(session_id, left)
            await setup_uow.chat_message_command.add_session_message(session_id, right)
            await setup_uow.chat_session_command.initialize_session_runtime_selection(session_id, right_id)
            await setup_uow.commit()

        async def delete(message_id: MessageId):
            return await DeleteChatMessageUseCase(
                uow=create_runtime_write_uow(sessions),
                storage=AsyncMock(spec=MediaStorageInterface),
            ).execute(
                DeleteChatMessageUseCaseRequest(
                    session_id=session_id,
                    message_id=message_id,
                    user_id=user_id,
                    expected_revision=1,
                )
            )

        results = await asyncio.gather(delete(left_id), delete(right_id), return_exceptions=True)
        successes = [result for result in results if not isinstance(result, BaseException)]
        errors = [result for result in results if isinstance(result, BaseException)]
        assert len(successes) == 1
        assert len(errors) == 1
        assert isinstance(errors[0], AppException)
        assert errors[0].error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

        deleted_id = successes[0].deleted_message_id
        remaining_leaf_id = right_id if deleted_id == left_id else left_id
        async with sessions() as verify_session:
            persisted_state = (
                await verify_session.execute(
                    text(
                        "SELECT s.revision, h.status, h.settled_revision, h.settlement_generation, "
                        "h.selection_kind, h.selected_message_id::text "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "WHERE s.id = :session_id"
                    ),
                    {"session_id": session_id},
                )
            ).one()
            message_ids = set(
                (
                    await verify_session.execute(
                        text("SELECT id::text FROM chat_messages WHERE session_id = :session_id"),
                        {"session_id": session_id},
                    )
                ).scalars()
            )

        assert tuple(persisted_state) == (2, "settled", 2, 3, "selected-leaf", str(remaining_leaf_id))
        assert message_ids == {str(root_id), str(remaining_leaf_id)}
    finally:
        await engine.dispose()
