"""Transactional rollback coverage for sibling-branch deletion."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select

from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.settled_graph_test_support import add_selected_settlement
from tests.integration.test_helpers import create_flushed_test_user
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN

STAGED_FAILURE_CASE_ID = "branch-delete-staged-failure"


@pytest.mark.asyncio
async def test_delete_chat_messages_rolls_back_when_one_planned_delete_fails(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mid-command failure rolls back earlier row deletes and the revision bump."""
    assert STAGED_FAILURE_CASE_ID == "branch-delete-staged-failure"
    owner_engine = create_async_engine(isolated_database_url)
    runtime_engine = create_async_engine(database_identity_test_credentials.runtime_url(isolated_database_url))
    runtime_session_factory = async_sessionmaker(runtime_engine, expire_on_commit=False)
    async with async_sessionmaker(owner_engine, expire_on_commit=False)() as setup_session:
        await setup_session.execute(
            text("SELECT set_config('app.runtime_write_epoch_token', :epoch_token, false)"),
            {"epoch_token": TEST_RUNTIME_WRITE_TOKEN},
        )
        user_id = await create_flushed_test_user(setup_session)
        session_id = uuid.uuid4()
        setup_session.add(
            InfraChatSession.model_validate(
                ChatSession(
                    id=session_id,
                    user_id=user_id,
                    title="Branch rollback",
                    created_at=datetime.now(UTC),
                    last_activity=datetime.now(UTC),
                )
            )
        )
        await setup_session.commit()

        parent_id = uuid.uuid4()
        sibling_a_id = uuid.uuid4()
        sibling_b_id = uuid.uuid4()

        def message(message_id: uuid.UUID, parent_message_id: uuid.UUID | None) -> InfraChatMessage:
            return InfraChatMessage(
                id=message_id,
                session_id=session_id,
                user_id=user_id,
                role=MessageRole.USER,
                parts=[{"type": "text", "text": str(message_id)}],
                text_content=str(message_id),
                parent_chat_message_id=parent_message_id,
                created_at=datetime.now(UTC),
            )

        setup_session.add(message(parent_id, None))
        setup_session.add(message(sibling_a_id, parent_id))
        setup_session.add(message(sibling_b_id, parent_id))
        await setup_session.flush()
        await add_selected_settlement(
            setup_session,
            session_id=session_id,
            selected_message_id=sibling_b_id,
            generation=4,
        )
        await setup_session.commit()

    original_delete = ChatMessageRepositoryImpl._delete_messages_in_session

    async def fail_after_delete(
        self: ChatMessageRepositoryImpl, session_id: uuid.UUID, message_ids: tuple[uuid.UUID, ...]
    ) -> bool:
        # The bulk DELETE really runs, then the transaction fails: settlement and delete must roll back together.
        assert await original_delete(self, session_id, message_ids)
        raise RuntimeError("injected second delete failure")

    monkeypatch.setattr(ChatMessageRepositoryImpl, "_delete_messages_in_session", fail_after_delete)

    try:
        with pytest.raises(RuntimeError, match="injected second delete failure"):
            await DeleteChatMessagesUseCase(uow=create_runtime_write_uow(runtime_session_factory)).execute(
                DeleteChatMessagesUseCaseRequest(
                    session_id=session_id,
                    target_message_id=sibling_a_id,
                    user_id=user_id,
                    expected_revision=1,
                )
            )

        async with async_sessionmaker(owner_engine, expire_on_commit=False)() as verify_session:
            remaining_result = await verify_session.execute(
                select(InfraChatMessage.id).where(InfraChatMessage.session_id == session_id)
            )
            assert set(remaining_result.scalars().all()) == {parent_id, sibling_a_id, sibling_b_id}
            session_result = await verify_session.execute(
                select(InfraChatSession).where(InfraChatSession.id == session_id)
            )
            assert session_result.scalar_one().revision == 1
            settlement_row = (
                await verify_session.execute(
                    text(
                        "SELECT settled_revision, settlement_generation, selection_kind, "
                        "selected_message_id::text FROM chat_session_settlements "
                        "WHERE session_id = :session_id"
                    ),
                    {"session_id": session_id},
                )
            ).one()
            assert tuple(settlement_row) == (1, 4, "selected-leaf", str(sibling_b_id))
    finally:
        await runtime_engine.dispose()
        await owner_engine.dispose()
