"""Tests for SendChatMessageUseCase message persistence and streaming behavior."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ReasoningPart, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


@pytest.mark.asyncio
async def test_send_chat_message_persists_text_extracted_from_sse_chunks() -> None:
    """Assistant persistence must not store raw SSE frames."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture(
            'data: {"type":"metadata","generation_request":{"model":"gpt-4o","prompt_length":1}}\n\n'
        )
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n')
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" world"},"finish_reason":"stop"}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=user_message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    streamed_chunks = [chunk async for chunk in response.completion]

    assert serialize_chat_stream_event(streamed_chunks[-1]) == "data: [DONE]\n\n"

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assistant_messages = [message for message in saved_messages if message.role == MessageRole.ASSISTANT]
    assert len(assistant_messages) == 1
    assert assistant_messages[0].text_content == "Hello world"
    assert "data:" not in assistant_messages[0].text_content


@pytest.mark.asyncio
async def test_persist_assistant_message_rejects_existing_assistant_with_different_payload() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[TextPart(type=ContentPartType.TEXT, text="existing")],
            parent_chat_message_id=None,
            created_at=datetime.now(UTC),
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await persist_assistant_message(
            uow=uow,
            session_id=session_id,
            user_id=user_id,
            message_id=assistant_message_id,
            parent_message_id=uuid.uuid4(),
            full_content="new",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            expected_revision=1,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_persist_assistant_message_reuses_existing_assistant_for_completed_retry() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    parent_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    persisted_result = await persist_assistant_message(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        full_content="completed",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=None,
        expected_revision=1,
    )
    retried_result = await persist_assistant_message(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        full_content="completed",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=None,
        expected_revision=1,
    )

    assert persisted_result.session_revision == 2
    assert retried_result.session_revision == 2
    assert retried_result.message == persisted_result.message


@pytest.mark.asyncio
async def test_send_chat_message_extracts_content_level_think_reasoning_before_persisting() -> None:
    """Content-level think envelopes are provider reasoning, not answer text."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"<think>plan</think>Hello"}}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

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
    _ = [chunk async for chunk in response.completion]

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assistant = [message for message in saved_messages if message.role == MessageRole.ASSISTANT][0]
    assert assistant.text_content == "Hello"
    assert [part.type for part in assistant.parts] == [ContentPartType.REASONING, ContentPartType.TEXT]
    reasoning = assistant.parts[0]
    assert isinstance(reasoning, ReasoningPart)
    assert reasoning.thinking == "plan"


@pytest.mark.asyncio
async def test_send_chat_message_does_not_duplicate_already_persisted_user_message() -> None:
    """Resending the same user message ID must not insert a duplicate row."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"Hi"},"finish_reason":"stop"}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, user_message)

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=user_message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    _ = [chunk async for chunk in response.completion]

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    user_messages = [message for message in saved_messages if message.role == MessageRole.USER]
    assert len(user_messages) == 1


@pytest.mark.asyncio
async def test_send_chat_message_does_not_persist_assistant_continuation_as_source_descendant() -> None:
    """Assistant continuation must not be stored as a child of the source assistant."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture(
            'data: {"choices":[{"delta":{"content":" continued"},"finish_reason":"stop"}]}\n\n'
        )
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="Question")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    source_assistant = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="Edited prefix")],
        parent_chat_message_id=parent_user.id,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=source_assistant,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    try:
        response = await usecase.execute(request)
        _ = [chunk async for chunk in response.completion]
    except AppException:
        pass

    provider.stream_chat_from_messages.assert_not_called()
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated_assistants = [
        message
        for message in saved_messages
        if message.role == MessageRole.ASSISTANT and message.id != source_assistant.id
    ]
    assert all(message.parent_chat_message_id != source_assistant.id for message in generated_assistants)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [MessageRole.ASSISTANT, MessageRole.SYSTEM])
async def test_send_chat_message_rejects_non_user_roles_for_assistant_response_generation(role: MessageRole) -> None:
    """The normal persisted-session send API should only accept user messages."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"generated"},"finish_reason":"stop"}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text="Not a user send")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    with pytest.raises(AppException):
        await usecase.execute(
            SendChatMessageUseCaseRequest(
                session_id=session_id,
                message=message,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )
    provider.stream_chat_from_messages.assert_not_called()


@pytest.mark.asyncio
async def test_send_chat_message_stream_error_is_persisted_as_a_failed_answer() -> None:
    """A structured stream error saves the received answer and marks it as failed."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def error_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
        yield event_from_sse_fixture('data: {"error":{"message":"boom"}}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = error_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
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
    streamed_chunks = [chunk async for chunk in response.completion]

    assert serialize_chat_stream_event(streamed_chunks[-1]) == "data: [DONE]\n\n"
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert [(message.role, message.text_content) for message in saved_messages] == [
        (MessageRole.USER, "D"),
        (MessageRole.ASSISTANT, "partial"),
    ]
    result = saved_messages[1].generation_result
    assert result is not None
    assert result.failure is not None
    assert result.finish_reason is None
