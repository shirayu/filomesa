"""Integration proofs for history-blocking durable action failure behavior."""

import uuid
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import ResendActionTarget, SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, NewDurableAction
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.usecase.chat.durable_send_admission import persist_initial_message_and_admit
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from tests.factories import (
    make_session_revision,
)
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow

_OpenFailure = Callable[[DurableActionRepositoryImpl, NewDurableAction], Awaitable[DurableActionRecord | None]]
_ClaimFailure = Callable[..., Awaitable[DurableActionRecord | None]]


@pytest.mark.asyncio
async def test_resend_with_stale_revision_after_title_bump_is_conflict(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"resend_stale_{uuid.uuid4().hex[:8]}",
            email=f"resend_stale_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="before",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    first_user_id: MessageId = uuid.uuid4()
    first_assistant_id: MessageId = uuid.uuid4()
    first_target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=first_user_id,
        parent_message_id=None,
        assistant_message_id=first_assistant_id,
    )
    first_admission = await persist_initial_message_and_admit(
        uow=create_runtime_write_uow(sessions),
        user_message=build_test_message(
            first_user_id,
            session_id,
            user.id,
            role=MessageRole.USER,
            content="stale root",
            created_at=now,
        ),
        session_id=session_id,
        user_id=user.id,
        message_id=first_user_id,
        expected_revision=make_session_revision(1),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=first_target,
    )
    first_assistant = await persist_assistant_message(
        uow=create_runtime_write_uow(sessions),
        session_id=session_id,
        user_id=user.id,
        message_id=first_assistant_id,
        parent_message_id=first_user_id,
        full_content="first answer",
        reasoning_content="",
        generation_request=None,
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=None,
        expected_revision=first_admission.action.opened_revision,
        durable_action=first_admission.action,
    )
    assert first_assistant.session_revision == 3
    title_uow = create_runtime_write_uow(sessions)
    async with title_uow:
        session = await title_uow.chat_session_query.get_session_by_id_for_user(user.id, session_id)
        assert session is not None
        titled = await title_uow.chat_session_command.update_session_for_user(
            session.model_copy(update={"title": "after"}),
            user.id,
            make_session_revision(3),
        )
        assert titled is not None
        assert titled.revision == 4
        await title_uow.commit()

    resent_user_id: MessageId = uuid.uuid4()
    resent_assistant_id: MessageId = uuid.uuid4()
    resend_target = ResendActionTarget(
        action_kind=DurableActionKind.RESEND,
        source_user_message_id=first_user_id,
        resent_user_message_id=resent_user_id,
        parent_message_id=None,
        assistant_message_id=resent_assistant_id,
    )
    with pytest.raises(AppException) as error:
        await persist_initial_message_and_admit(
            uow=create_runtime_write_uow(sessions),
            user_message=build_test_message(
                resent_user_id,
                session_id,
                user.id,
                role=MessageRole.USER,
                content="stale root",
                created_at=now,
            ),
            session_id=session_id,
            user_id=user.id,
            message_id=resent_user_id,
            expected_revision=make_session_revision(3),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=resend_target,
        )
    assert error.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    await engine.dispose()


async def _history_blocking_snapshot(session: AsyncSession, session_id: SessionId) -> tuple[object, ...]:
    session_row = (
        await session.execute(
            text("SELECT revision FROM chat_sessions WHERE id = :session_id"),
            {"session_id": session_id},
        )
    ).one()
    messages = (
        await session.execute(
            text(
                "SELECT id::text, role, parent_chat_message_id::text "
                "FROM chat_messages WHERE session_id = :session_id ORDER BY created_at, id"
            ),
            {"session_id": session_id},
        )
    ).all()
    actions = (
        await session.execute(
            text(
                "SELECT id::text, state, opened_revision "
                "FROM durable_chat_actions WHERE session_id = :session_id ORDER BY created_at, id"
            ),
            {"session_id": session_id},
        )
    ).all()
    settlement = (
        await session.execute(
            text(
                "SELECT status, settled_revision, selection_kind, selected_message_id::text "
                "FROM chat_session_settlements WHERE session_id = :session_id"
            ),
            {"session_id": session_id},
        )
    ).one()
    return (
        session_row,
        tuple(messages),
        tuple(actions),
        settlement,
    )


async def _assert_history_blocking_failure_rolls_back(
    integration_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    *,
    fail_open: bool,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"hb_atomic_{uuid.uuid4().hex[:8]}",
            email=f"hb_atomic_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="history blocking atomicity",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    action_id: ActionId = uuid.uuid4()
    request_correlation_id: RequestCorrelationId = uuid.uuid4()
    user_message_id: MessageId = uuid.uuid4()
    assistant_message_id: MessageId = uuid.uuid4()
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    user_message = build_test_message(
        user_message_id,
        session_id,
        user.id,
        role=MessageRole.USER,
        content="hello",
        created_at=now,
    )

    verify = sessions()
    try:
        before = await _history_blocking_snapshot(verify, session_id)
    finally:
        await verify.close()

    if fail_open:

        async def fail_open_action(
            self: DurableActionRepositoryImpl,
            action: NewDurableAction,
        ) -> DurableActionRecord | None:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "injected durable open failure")

        typed_fail_open_action: _OpenFailure = fail_open_action
        monkeypatch.setattr(DurableActionRepositoryImpl, "open_action", typed_fail_open_action)
    else:

        async def lose_claim(
            self: DurableActionRepositoryImpl,
            *,
            action_id: ActionId,
            owner_id: object,
        ) -> DurableActionRecord | None:
            return None

        typed_lose_claim: _ClaimFailure = lose_claim
        monkeypatch.setattr(DurableActionRepositoryImpl, "claim_action", typed_lose_claim)

    uow = create_runtime_write_uow(sessions)
    with pytest.raises(AppException):
        await persist_initial_message_and_admit(
            uow=uow,
            user_message=user_message,
            session_id=session_id,
            user_id=user.id,
            message_id=user_message_id,
            expected_revision=make_session_revision(1),
            action_id=action_id,
            request_correlation_id=request_correlation_id,
            target=target,
        )

    verify = sessions()
    try:
        assert await _history_blocking_snapshot(verify, session_id) == before
    finally:
        await verify.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_history_blocking_open_failure_rolls_back_initial_mutation(
    integration_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _assert_history_blocking_failure_rolls_back(
        integration_database_url,
        monkeypatch,
        fail_open=True,
    )


@pytest.mark.asyncio
async def test_history_blocking_claim_failure_rolls_back_open_and_initial_mutation(
    integration_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _assert_history_blocking_failure_rolls_back(
        integration_database_url,
        monkeypatch,
        fail_open=False,
    )
