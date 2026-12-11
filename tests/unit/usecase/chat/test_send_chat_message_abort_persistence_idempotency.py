"""Additional focused coverage split from the sibling contract test module."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session
from tests.unit.usecase.chat.test_send_chat_message_abort_persistence import (
    _make_usecase,
    _user_message,
)


@pytest.mark.asyncio
async def test_send_chat_message_cancellation_before_delta_does_not_persist() -> None:
    """Cancellation before any saveable delta does not create an aborted assistant."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        await release_stream.wait()
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"late"}}]}\n\n')

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = _user_message()
    usecase = _make_usecase(uow, provider)
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert [message for message in saved_messages if message.role == MessageRole.ASSISTANT] == []


@pytest.mark.asyncio
async def test_send_chat_message_rejects_duplicate_assistant_message_id() -> None:
    """A reused assistant ID must prove identical payload before becoming no-op."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"new"}}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    duplicate_id = uuid.uuid4()
    user_message = _user_message()
    existing_assistant = ChatMessage(
        id=duplicate_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="old")],
        parent_chat_message_id=user_message.id,
        created_at=datetime.now(UTC),
    )
    usecase = _make_usecase(uow, provider)
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, existing_assistant)

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=duplicate_id,
            chat_prompt_config=None,
        )
    )

    with pytest.raises(AppException) as exc_info:
        _ = [chunk async for chunk in response.completion]

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
