"""Integration proof for durable action admission open atomicity."""

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import (
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, NewDurableAction
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.usecase.chat.durable_send_admission import persist_initial_message_and_admit
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from tests.factories import (
    make_session_revision,
)
from tests.integration.conftest import build_test_message, build_test_session, create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow

_OpenFailure = Callable[[DurableActionRepositoryImpl, NewDurableAction], Awaitable[DurableActionRecord | None]]
_ClaimFailure = Callable[..., Awaitable[DurableActionRecord | None]]


async def _create_session(db_session: AsyncSession, user_id: UserId, now: datetime) -> SessionId:
    session_id: SessionId = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(
            session_id,
            user_id,
            title="durable action atomicity",
            created_at=now,
            last_activity=now,
        )
    )
    return session_id


def _tree_stable_action(
    *,
    session_id: SessionId,
    user_id: UserId,
    opened_revision: SessionRevision,
) -> NewDurableAction:
    target = RegenerateActionTarget(
        action_kind=DurableActionKind.REGENERATE,
        source_assistant_message_id=uuid.uuid4(),
        parent_user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
    )
    return NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.REGENERATE,
        effect=SettlementEffect.TREE_STABLE,
        target=target,
        target_digest=hashlib.sha256(
            json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        assistant_message_id=target.assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=opened_revision,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )


@pytest.mark.asyncio
async def test_open_action_rejects_stale_opened_revision_without_partial_state(db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = await _create_session(db_session, user_id, now)
    repository = DurableActionRepositoryImpl(db_session)
    action = _tree_stable_action(
        session_id=session_id,
        user_id=user_id,
        opened_revision=make_session_revision(2),
    )

    opened = await repository.open_action(action)

    assert opened is None
    assert await repository.get_action(action.action_id) is None
    settlement = await repository.get_settlement(session_id)
    assert settlement is not None
    assert settlement.status == RuntimeHistoryStatus.SETTLED
    assert settlement.settled_revision == 1


@pytest.mark.asyncio
async def test_regular_revision_bump_rejects_active_durable_action(db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = await _create_session(db_session, user_id, now)
    repository = DurableActionRepositoryImpl(db_session)
    action = _tree_stable_action(
        session_id=session_id,
        user_id=user_id,
        opened_revision=make_session_revision(1),
    )
    opened = await repository.open_action(action)
    assert opened is not None

    bumped = await ChatSessionRepositoryImpl(db_session).bump_session_revision_for_user(
        user_id=user_id,
        session_id=session_id,
        expected_revision=make_session_revision(1),
    )

    assert bumped is None
    session = await ChatSessionRepositoryImpl(db_session).get_session_by_id(session_id)
    assert session is not None
    assert session.revision == 1


@pytest.mark.asyncio
async def test_title_revision_bump_advances_settlement_for_next_history_blocking_open(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"title_settlement_{uuid.uuid4().hex[:8]}",
            email=f"title_settlement_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="before title update",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        session = await setup.chat_session_query.get_session_by_id_for_user(user.id, session_id)
        assert session is not None
        updated = await setup.chat_session_command.update_session_for_user(
            session.model_copy(update={"title": "after title update"}),
            user.id,
            make_session_revision(1),
        )
        assert updated is not None
        assert updated.revision == 2
        settlement = await setup.durable_action.get_settlement(session_id)
        assert settlement is not None
        assert settlement.status == RuntimeHistoryStatus.SETTLED
        assert settlement.settled_revision == 2
        await setup.commit()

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
        content="hello after title",
        created_at=now,
    )

    uow = create_runtime_write_uow(sessions)
    try:
        admission = await persist_initial_message_and_admit(
            uow=uow,
            user_message=user_message,
            session_id=session_id,
            user_id=user.id,
            message_id=user_message_id,
            expected_revision=make_session_revision(2),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=target,
        )
        assert admission.action.base_revision == 2
        assert admission.action.opened_revision == 3
        assistant = await persist_assistant_message(
            uow=create_runtime_write_uow(sessions),
            session_id=session_id,
            user_id=user.id,
            message_id=assistant_message_id,
            parent_message_id=user_message_id,
            full_content="answer after title",
            reasoning_content="",
            generation_request=None,
            generation_result=GenerationResult(finish_reason=FinishReason.STOP),
            generation_telemetry=None,
            expected_revision=admission.action.opened_revision,
            durable_action=admission.action,
        )
        assert assistant.session_revision == 4
        verify = create_runtime_write_uow(sessions)
        async with verify:
            settlement = await verify.durable_action.get_settlement(session_id)
            assert settlement is not None
            assert settlement.status == RuntimeHistoryStatus.SETTLED
            assert settlement.settled_revision == 4
            assert settlement.selection_kind == RuntimeSelectionKind.SELECTED_LEAF
            assert settlement.selected_message_id == assistant_message_id
            action = await verify.durable_action.get_action(admission.action.action_id)
            assert action is not None
            assert action.state == DurableActionState.CLOSED
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_resend_history_blocking_open_after_settled_send(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"resend_settlement_{uuid.uuid4().hex[:8]}",
            email=f"resend_settlement_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="resend settlement",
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
            content="resend root",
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

    resent_user_id: MessageId = uuid.uuid4()
    resent_assistant_id: MessageId = uuid.uuid4()
    resend_target = ResendActionTarget(
        action_kind=DurableActionKind.RESEND,
        source_user_message_id=first_user_id,
        resent_user_message_id=resent_user_id,
        parent_message_id=None,
        assistant_message_id=resent_assistant_id,
    )
    provider_registry = MagicMock()
    provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    provider_registry.resolve_async = AsyncMock(return_value=MagicMock())
    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(sessions),
        storage=MagicMock(),
        provider_registry=provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
        stream_registry=InProcessChatStreamRegistry(),
        uow_factory=lambda: create_runtime_write_uow(sessions),
        background_task_supervisor=BackgroundTaskSupervisor(shutdown_grace_seconds=5),
    )

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            user_id=user.id,
            message=build_test_message(
                resent_user_id,
                session_id,
                user.id,
                role=MessageRole.USER,
                content="resend root",
                created_at=now,
            ),
            expected_revision=make_session_revision(3),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=resend_target,
            action_kind=DurableActionKind.RESEND,
            assistant_message_id=resent_assistant_id,
            model_identifier=ModelIdentifier.parse("e2e-master/mock"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )
    assert response.completion is not None
    await engine.dispose()
