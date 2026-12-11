"""Real-database regressions for continuation source deletion settlement."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_tree_action_admission import admit_tree_stable_action
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow

NON_DURABLE_CASE_ID = "continuation-source-delete-settled-selection"
DURABLE_CASE_ID = "durable-continuation-source-delete-terminal-selection"
DURABLE_ROLLBACK_CASE_ID = "durable-continuation-source-delete-rollback"


async def _seed_selected_source(
    sessions: async_sessionmaker[AsyncSession],
) -> tuple[UserId, SessionId, ChatMessage, MessageId]:
    uow = create_runtime_write_uow(sessions)
    async with uow:
        user = await uow.user.create_user(
            username=f"continuation_{uuid.uuid4().hex[:8]}",
            email=f"continuation_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await uow.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await uow.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="Continuation source delete",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        parent_id: MessageId = uuid.uuid4()
        parent = build_test_message(
            parent_id,
            session_id,
            user.id,
            role=MessageRole.USER,
            content="question",
            created_at=now,
        )
        source = build_test_message(
            uuid.uuid4(),
            session_id,
            user.id,
            role=MessageRole.ASSISTANT,
            content="source answer",
            created_at=now,
        )
        source.parent_chat_message_id = parent_id
        await uow.chat_message_command.add_session_message(session_id, parent)
        persisted_source = await uow.chat_message_command.add_session_message(session_id, source)
        assert persisted_source.id is not None
        await uow.chat_session_command.initialize_session_runtime_selection(
            session_id,
            persisted_source.id,
        )
        await uow.commit()
    return user.id, session_id, persisted_source, parent_id


async def _admit_durable_source_delete(
    sessions: async_sessionmaker[AsyncSession],
    *,
    user_id: UserId,
    session_id: SessionId,
    source_message_id: MessageId,
    parent_message_id: MessageId,
    assistant_message_id: MessageId,
) -> DurableActionRecord:
    return await admit_tree_stable_action(
        uow=create_runtime_write_uow(sessions),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        expected_revision=1,
        target=ContinueActionTarget(
            action_kind=DurableActionKind.CONTINUE,
            source_assistant_message_id=source_message_id,
            parent_message_id=parent_message_id,
            assistant_message_id=assistant_message_id,
            delete_source=True,
        ),
    )


@pytest.mark.asyncio
async def test_non_durable_continuation_source_delete_selects_inserted_successor(
    integration_database_url: str,
) -> None:
    """The production persistence path replaces a selected source atomically."""
    assert NON_DURABLE_CASE_ID == "continuation-source-delete-settled-selection"
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        user_id, session_id, source, parent_id = await _seed_selected_source(sessions)
        assert source.id is not None
        assistant_message_id: MessageId = uuid.uuid4()
        request = ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )

        persisted = await persist_continuation_message(
            uow=create_runtime_write_uow(sessions),
            request=request,
            source_message=source,
            full_content="source answer continued",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=True,
        )

        async with sessions() as verify_session:
            state = (
                await verify_session.execute(
                    text(
                        "SELECT s.revision, h.status, h.settled_revision, "
                        "h.settlement_generation, h.selection_kind, h.selected_message_id::text "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "WHERE s.id = :session_id"
                    ),
                    {"session_id": session_id},
                )
            ).one()
            messages = (
                await verify_session.execute(
                    text(
                        "SELECT id::text, parent_chat_message_id::text, deleted_source_message_id::text "
                        "FROM chat_messages WHERE session_id = :session_id ORDER BY id"
                    ),
                    {"session_id": session_id},
                )
            ).all()

        assert persisted.session_revision == 2
        assert tuple(state) == (2, "settled", 2, 3, "selected-leaf", str(assistant_message_id))
        assert {tuple(row) for row in messages} == {
            (str(parent_id), None, None),
            (str(assistant_message_id), str(parent_id), str(source.id)),
        }

        replay = await persist_continuation_message(
            uow=create_runtime_write_uow(sessions),
            request=request,
            source_message=source,
            full_content="source answer continued",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=True,
        )
        async with sessions() as replay_verify_session:
            replay_state = (
                await replay_verify_session.execute(
                    text(
                        "SELECT s.revision, h.settled_revision, h.settlement_generation, "
                        "h.selected_message_id::text, count(m.id) "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "JOIN chat_messages m ON m.session_id = s.id WHERE s.id = :session_id "
                        "GROUP BY s.revision, h.settled_revision, h.settlement_generation, h.selected_message_id"
                    ),
                    {"session_id": session_id},
                )
            ).one()
        assert replay.evidence.replayed is True
        assert tuple(replay_state) == (2, 2, 3, str(assistant_message_id), 2)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_durable_continuation_source_delete_uses_terminalization_as_settlement_owner(
    integration_database_url: str,
) -> None:
    """Durable source deletion leaves settlement ownership to terminalization."""
    assert DURABLE_CASE_ID == "durable-continuation-source-delete-terminal-selection"
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        user_id, session_id, source, parent_id = await _seed_selected_source(sessions)
        assert source.id is not None
        assistant_message_id: MessageId = uuid.uuid4()
        action = await _admit_durable_source_delete(
            sessions,
            user_id=user_id,
            session_id=session_id,
            source_message_id=source.id,
            parent_message_id=parent_id,
            assistant_message_id=assistant_message_id,
        )
        request = ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )

        persisted = await persist_continuation_message(
            uow=create_runtime_write_uow(sessions),
            request=request,
            source_message=source,
            full_content="source answer durable continuation",
            reasoning_content="",
            generation_request=None,
            generation_result=GenerationResult(finish_reason=FinishReason.STOP),
            generation_telemetry=None,
            delete_source_after_continue=True,
            durable_action=action,
        )

        async with sessions() as verify_session:
            state = (
                await verify_session.execute(
                    text(
                        "SELECT s.revision, h.status, h.settled_revision, h.settlement_generation, "
                        "h.selection_kind, h.selected_message_id::text, a.state, a.terminal_result "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "JOIN durable_chat_actions a ON a.session_id = s.id WHERE s.id = :session_id"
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

        assert persisted.session_revision == 2
        assert tuple(state) == (
            2,
            "settled",
            2,
            3,
            "selected-leaf",
            str(assistant_message_id),
            "closed",
            {"status": "persisted", "partial": False},
        )
        assert message_ids == {str(parent_id), str(assistant_message_id)}
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_durable_continuation_source_delete_failure_rolls_back_first_write(
    integration_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A source-delete failure preserves the admitted action and all prior graph state."""
    assert DURABLE_ROLLBACK_CASE_ID == "durable-continuation-source-delete-rollback"
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        user_id, session_id, source, parent_id = await _seed_selected_source(sessions)
        assert source.id is not None
        assistant_message_id: MessageId = uuid.uuid4()
        action = await _admit_durable_source_delete(
            sessions,
            user_id=user_id,
            session_id=session_id,
            source_message_id=source.id,
            parent_message_id=parent_id,
            assistant_message_id=assistant_message_id,
        )

        async def fail_source_delete(
            self: ChatMessageRepositoryImpl,
            session_id: SessionId,
            message_ids: tuple[MessageId, ...],
        ) -> bool:
            del self, session_id, message_ids
            raise RuntimeError("injected continuation source delete failure")

        monkeypatch.setattr(
            ChatMessageRepositoryImpl,
            "_delete_messages_in_session",
            fail_source_delete,
        )
        request = ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )

        with pytest.raises(RuntimeError, match="injected continuation source delete failure"):
            await persist_continuation_message(
                uow=create_runtime_write_uow(sessions),
                request=request,
                source_message=source,
                full_content="source answer failed continuation",
                reasoning_content="",
                generation_request=None,
                generation_result=GenerationResult(finish_reason=FinishReason.STOP),
                generation_telemetry=None,
                delete_source_after_continue=True,
                durable_action=action,
            )

        async with sessions() as verify_session:
            state = (
                await verify_session.execute(
                    text(
                        "SELECT s.revision, h.status, h.settled_revision, h.settlement_generation, "
                        "h.selection_kind, h.selected_message_id, a.state, a.terminal_result "
                        "FROM chat_sessions s JOIN chat_session_settlements h ON h.session_id = s.id "
                        "JOIN durable_chat_actions a ON a.session_id = s.id WHERE s.id = :session_id"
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

        assert tuple(state) == (1, "unsettled", None, 2, None, None, "claimed", None)
        assert message_ids == {str(parent_id), str(source.id)}
    finally:
        await engine.dispose()
