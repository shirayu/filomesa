"""Edge tests for SendChatMessageUseCase streaming persistence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import StreamErrorEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


@pytest.mark.asyncio
async def test_send_chat_message_rejects_request_options_for_unsupported_provider() -> None:
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_identifier_async.return_value = None
    registry.resolve_async.return_value = provider
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    request = SendChatMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        message=ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
        ),
        user_id=uuid.uuid4(),
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        provider_request_options=ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}}),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as error:
        await usecase.execute(request)

    assert error.value.error_code is ProviderErrorCode.REQUEST_OPTIONS_INVALID


@pytest.mark.asyncio
async def test_send_chat_message_stream_error_without_done_is_persisted_as_an_empty_failure() -> None:
    """Structured stream errors without DONE forward metadata and the error, with no invented DONE."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def error_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"error":{"message":"boom"}}\n\n')

    provider.stream_chat_from_messages.side_effect = error_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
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

    chunks = [chunk async for chunk in response.completion]
    assert [str(chunk.kind) for chunk in chunks] == ["metadata", "error"]
    assert isinstance(chunks[1], StreamErrorEvent)
    assert chunks[1].data.error.detail == "boom"
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    (failed,) = [message for message in saved_messages if message.role == MessageRole.ASSISTANT]
    assert failed.text_content == ""
    assert failed.is_interrupted_without_output()
