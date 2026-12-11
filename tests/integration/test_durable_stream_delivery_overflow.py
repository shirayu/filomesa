"""Integration proof that a stalled durable stream consumer does not truncate persistence."""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamChoice, StreamDelta
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind, RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.factories import make_session_revision
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


@pytest.mark.parametrize("stop_after_overflow", [False, True], ids=["provider-completes", "stop-after-overflow"])
@pytest.mark.asyncio
async def test_stalled_durable_consumer_reports_overflow_and_persists_canonical_output(
    integration_database_url: str,
    stop_after_overflow: bool,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"stream_overflow_{uuid.uuid4().hex[:8]}",
            email=f"stream_overflow_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="stream overflow",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    user_message_id: MessageId = uuid.uuid4()
    assistant_message_id: MessageId = uuid.uuid4()
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    provider_exhausted = asyncio.Event()
    provider_paused_after_overflow = asyncio.Event()
    provider_chunks = [f"fixture-{index:03d};" for index in range(140)]

    async def mock_stream(*_args: object, **_kwargs: object):
        for index, chunk in enumerate(provider_chunks):
            yield ProviderChunkEvent(choices=[StreamChoice(delta=StreamDelta(content=chunk))])
            if stop_after_overflow and index == 128:
                provider_paused_after_overflow.set()
                await asyncio.Event().wait()
        provider_exhausted.set()

    stream_registry = InProcessChatStreamRegistry()
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = mock_stream
    provider_registry = MagicMock()
    provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    provider_registry.resolve_async = AsyncMock(return_value=provider)
    supervisor = BackgroundTaskSupervisor(shutdown_grace_seconds=5)
    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(sessions),
        storage=MagicMock(),
        provider_registry=provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
        stream_registry=stream_registry,
        uow_factory=lambda: create_runtime_write_uow(sessions),
        background_task_supervisor=supervisor,
    )

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            user_id=user.id,
            message=build_test_message(
                user_message_id,
                session_id,
                user.id,
                role=MessageRole.USER,
                content="request complete answer",
                created_at=now,
            ),
            expected_revision=make_session_revision(1),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=target,
            action_kind=DurableActionKind.SEND,
            assistant_message_id=assistant_message_id,
            model_identifier=ModelIdentifier.parse("e2e-stream-overflow/mock"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )

    control_frame = await anext(response.completion)
    assert str(assistant_message_id) in serialize_chat_stream_event(control_frame)
    if stop_after_overflow:
        await asyncio.wait_for(provider_paused_after_overflow.wait(), timeout=5)
        stop_result = await stream_registry.request_stop(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
        )
        assert stop_result.persisted
    else:
        await asyncio.wait_for(provider_exhausted.wait(), timeout=5)

    delivered_chunks: list[str] = []
    with pytest.raises(AppException):
        async for chunk in response.completion:
            delivered_chunks.append(serialize_chat_stream_event(chunk))

    await supervisor.stop()
    verify = create_runtime_write_uow(sessions)
    async with verify:
        messages = await verify.chat_message_list.list_session_messages(
            session_id=session_id,
            offset=0,
            limit=None,
            order="asc",
        )
        assistant = next((message for message in messages if message.id == assistant_message_id), None)
        settlement = await verify.durable_action.get_settlement(session_id)

    assert assistant is not None
    expected_content = "".join(provider_chunks[:129] if stop_after_overflow else provider_chunks)
    assert assistant.text_content == expected_content
    assert len(delivered_chunks) == 128
    assert settlement is not None
    assert settlement.status == RuntimeHistoryStatus.SETTLED
    assert settlement.selected_message_id == assistant_message_id
    await engine.dispose()
