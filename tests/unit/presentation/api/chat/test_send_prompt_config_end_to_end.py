"""API-schema-to-provider coverage for saved chat prompt configuration."""

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.requests import Request

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.api.chat_messages import send_chat_message
from filomesa.presentation.schemas.requests.durable_chat import SendChatMessageRequest
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session


@pytest.mark.asyncio
async def test_send_request_schema_config_reaches_provider_history_selection() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    first_user_id, prior_assistant_id = uuid.uuid4(), uuid.uuid4()
    first_user = ChatMessage(
        id=first_user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="old question")],
        session_id=session_id,
        user_id=user_id,
    )
    prior_assistant = ChatMessage(
        id=prior_assistant_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="last answer")],
        session_id=session_id,
        user_id=user_id,
        parent_chat_message_id=first_user_id,
    )
    await uow.chat_message_command.add_session_message(session_id, first_user)
    await uow.chat_message_command.add_session_message(session_id, prior_assistant)

    actual_provider_messages: list[Any] = []
    provider = MagicMock()

    async def capture(messages: list[Any], *args: Any, **kwargs: Any):
        actual_provider_messages.extend(messages)
        yield event_from_sse_fixture("generated answer")

    provider.stream_chat_from_messages.side_effect = capture
    registry = MagicMock()
    registry.resolve_identifier_async = AsyncMock(return_value=None)
    registry.resolve_async = AsyncMock(return_value=provider)
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=AsyncMock(),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    current_id, assistant_id = uuid.uuid4(), uuid.uuid4()
    wire_request = SendChatMessageRequest.model_validate(
        {
            "action_kind": "send",
            "target": {
                "action_kind": "send",
                "user_message_id": str(current_id),
                "parent_message_id": str(prior_assistant_id),
                "assistant_message_id": str(assistant_id),
            },
            "message": {
                "id": str(current_id),
                "role": "user",
                "parts": [{"type": "text", "text": "current question"}],
                "parent_chat_message_id": str(prior_assistant_id),
            },
            "model": "openai/gpt-4o",
            "chat_prompt_config": {"history_message_count": 1},
            "params": {},
            "assistant_message_id": str(assistant_id),
            "expected_revision": 1,
        }
    )
    response = await send_chat_message(
        http_request=Request({"type": "http", "path": "/api/test", "headers": []}),
        session_id=session_id,
        request=wire_request,
        current_user=User(id=user_id, username="prompt-test"),
        usecase=usecase,
    )
    async for _ in response.body_iterator:
        pass

    assert [(message.role, message.text_content) for message in actual_provider_messages] == [
        (MessageRole.ASSISTANT, "last answer"),
        (MessageRole.USER, "current question"),
    ]
    persisted_current = await uow.chat_message_by_id_query.get_message_in_session(session_id, current_id)
    assert persisted_current is not None
    assert persisted_current.text_content == "current question"
