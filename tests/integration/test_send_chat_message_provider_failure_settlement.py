"""Integration proof that a provider failure settles the durable action via fallback.

Unit coverage (`tests/unit/usecase/chat/test_send_chat_message_provider_errors.py`) proves
the use case does not reclassify a provider iterator error. Coverage of
`settle_claimed_action_fallback` itself lives in
`tests/unit/usecase/chat/test_durable_action_settlement_fallback.py`. Neither proves the
wiring between them: that a live provider exception during a durable-action stream
actually reaches the `except Exception` branch in `_response_generator` and is persisted
to the real database as a fallback settlement, rather than leaving the durable action
claimed forever.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind, RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.factories import make_session_revision
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


@pytest.mark.asyncio
async def test_provider_failure_during_durable_stream_settles_action_via_fallback(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"provider_failure_{uuid.uuid4().hex[:8]}",
            email=f"provider_failure_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="provider failure",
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
    user_message = build_test_message(
        user_message_id,
        session_id,
        user.id,
        role=MessageRole.USER,
        content="trigger a provider failure",
        created_at=now,
    )

    async def failing_stream(*_args: object, **_kwargs: object):
        raise RuntimeError("upstream provider returned 429")
        yield event_from_sse_fixture("")  # noqa: unreachable - keeps this an async generator function

    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = failing_stream
    provider_registry = MagicMock()
    provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    provider_registry.resolve_async = AsyncMock(return_value=provider)

    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(sessions),
        storage=MagicMock(),
        provider_registry=provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
        stream_registry=InProcessChatStreamRegistry(),
        uow_factory=lambda: create_runtime_write_uow(sessions),
    )

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            user_id=user.id,
            message=user_message,
            expected_revision=make_session_revision(1),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=target,
            action_kind=DurableActionKind.SEND,
            assistant_message_id=assistant_message_id,
            model_identifier=ModelIdentifier.parse("e2e-provider-failure/mock"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )

    with pytest.raises(RuntimeError, match="upstream provider returned 429"):
        async for _ in response.completion:
            pass

    verify = create_runtime_write_uow(sessions)
    async with verify:
        settlement = await verify.durable_action.get_settlement(session_id)
        assert settlement is not None
        assert settlement.status == RuntimeHistoryStatus.SETTLED
        assert settlement.settled_action_id is not None
        action = await verify.durable_action.get_owner_scoped_terminal_action(
            session_id=session_id,
            action_id=settlement.settled_action_id,
        )
        assert action.terminal_result == {"status": "provider-failed"}
    await engine.dispose()
