"""Tests for SendChatMessageUseCase abort persistence."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ProviderChunkEvent, StreamChoice, StreamDelta
from filomesa.domain.value_objects.content_part import ContentPartType, ReasoningPart, TextPart
from filomesa.domain.value_objects.generation_record import GenerationTelemetry, PartTelemetry
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat import send_chat_message_streaming_finalize
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from filomesa.usecase.chat.stream_abort_persistence import (
    PersistedAssistantMessageResult,
    persist_aborted_send_partial,
)
from filomesa.usecase.chat.stream_persistence import AssistantStreamState, aborted_generation_result
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


def _make_usecase(
    uow: StubUnitOfWork,
    provider: LLMProviderInterface,
    *,
    abort_persist_timeout_seconds: int = 5,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> SendChatMessageUseCase:
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    return SendChatMessageUseCase(
        uow=uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=abort_persist_timeout_seconds,
        resource_supervisor=resource_supervisor,
    )


def _user_message() -> ChatMessage:
    return ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_persist_aborted_send_partial_returns_none_when_persist_raises_app_exception(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def reject_persist(**kwargs: Any) -> PersistedAssistantMessageResult:
        del kwargs
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "stale")

    state = AssistantStreamState()
    state.capture(event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'), None)
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()

    async def reject_cleanup(*args: Any, **kwargs: Any) -> object:
        close = getattr(args[0], "close", None)
        if callable(close):
            close()
        del kwargs
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "stale")

    monkeypatch.setattr("filomesa.usecase.chat.stream_abort_persistence.run_bounded_cleanup", reject_cleanup)

    with caplog.at_level(logging.WARNING):
        result = await persist_aborted_send_partial(
            persist_assistant_message=reject_persist,
            stream_state=state,
            session_id=session_id,
            user_id=uuid.uuid4(),
            assistant_message_id=assistant_message_id,
            parent_message_id=uuid.uuid4(),
            timeout_seconds=1,
            logger=logging.getLogger(__name__),
            expected_revision=1,
        )

    assert result is None
    assert "Failed to persist aborted send stream partial" in caplog.text


@pytest.mark.asyncio
async def test_send_chat_message_persists_aborted_partial_with_request_assistant_id() -> None:
    """Client cancellation after a non-empty delta persists the partial assistant as aborted."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()
    pending_captured = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
        yield ProviderChunkEvent(
            choices=[StreamChoice(index=0, delta=StreamDelta())],
            pending_content="<thought>unfinished",
        )
        pending_captured.set()
        await release_stream.wait()

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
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
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    first_event = await anext(response.completion)
    assert first_event == event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.wait_for(pending_captured.wait(), timeout=1)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assistant_messages = [message for message in saved_messages if message.role == MessageRole.ASSISTANT]
    assert len(assistant_messages) == 1
    assert assistant_messages[0].id == assistant_message_id
    assert assistant_messages[0].text_content == "partial<thought>unfinished"
    assert assistant_messages[0].generation_result is not None
    assert assistant_messages[0].generation_result.finish_reason == "aborted"


@pytest.mark.asyncio
async def test_send_chat_message_persists_aborted_reasoning_only_partial() -> None:
    """Reasoning-only deltas count as received partial content for abort persistence."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"reasoning_content":"thinking"}}]}\n\n')
        await release_stream.wait()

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
    assert await anext(response.completion)
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assistant = [message for message in saved_messages if message.role == MessageRole.ASSISTANT][0]
    assert [part.type for part in assistant.parts] == [ContentPartType.REASONING]
    reasoning_part = assistant.parts[0]
    assert isinstance(reasoning_part, ReasoningPart)
    assert reasoning_part.thinking == "thinking"
    assert assistant.generation_result is not None
    assert assistant.generation_result.finish_reason == "aborted"


@pytest.mark.asyncio
async def test_send_chat_message_abort_persist_timeout_returns_cancellation(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Abort persistence timeout logs a warning and preserves the original cancellation."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
        await release_stream.wait()

    async def never_persist(**kw: Any) -> Any:
        await asyncio.Event().wait()

    async def immediate_timeout(awaitable: Coroutine[Any, Any, Any], *, timeout: float) -> Any:
        awaitable.close()
        raise TimeoutError

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    user_message = _user_message()
    resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)
    usecase = _make_usecase(
        uow,
        provider,
        abort_persist_timeout_seconds=1,
        resource_supervisor=resource_supervisor,
    )
    monkeypatch.setattr(send_chat_message_streaming_finalize, "persist_assistant_message", never_persist)
    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", immediate_timeout)
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    caplog.set_level(logging.WARNING, logger="filomesa.usecase.chat.send_chat_message")

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    assert await anext(response.completion)
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert [message for message in saved_messages if message.id == assistant_message_id] == []
    assert "Timed out persisting aborted send stream partial" in caplog.text
    assert str(session_id) in caplog.text
    assert str(assistant_message_id) in caplog.text
    resource_supervisor.emit_runtime_resource_fatal.assert_called_once()
    cause = resource_supervisor.emit_runtime_resource_fatal.call_args.kwargs["cause"]
    assert "Timed out persisting aborted send stream partial" in cause
    assert str(session_id) in cause
    assert str(assistant_message_id) in cause


@pytest.mark.asyncio
async def test_send_chat_message_abort_repersist_existing_assistant_is_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If cancellation happens after normal save, abort re-save treats the same message as success."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"complete"}}]}\n\n')

    provider.stream_chat_from_messages.side_effect = sse_stream
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    user_message = _user_message()
    usecase = _make_usecase(uow, provider)
    original_persist = persist_assistant_message
    first_call = True

    async def persist_then_cancel(**kw: Any) -> Any:
        nonlocal first_call
        persisted_message = await original_persist(**kw)
        if first_call:
            first_call = False
            raise asyncio.CancelledError
        return persisted_message

    monkeypatch.setattr(send_chat_message_streaming_finalize, "persist_assistant_message", persist_then_cancel)
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    assert await anext(response.completion)
    with pytest.raises(asyncio.CancelledError):
        await anext(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [message for message in saved_messages if message.id == assistant_message_id]
    assert len(generated) == 1
    assert generated[0].text_content == "complete"


@pytest.mark.asyncio
async def test_send_chat_message_abort_rejects_existing_assistant_with_different_payload() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    existing_assistant = ChatMessage(
        id=assistant_message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="old partial")],
        parent_chat_message_id=parent_message_id,
        created_at=datetime.now(UTC),
    )
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, existing_assistant)

    with pytest.raises(AppException) as exc_info:
        await persist_assistant_message(
            uow=uow,
            session_id=session_id,
            user_id=user_id,
            message_id=assistant_message_id,
            parent_message_id=parent_message_id,
            full_content="new partial",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            expected_revision=1,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_send_chat_message_abort_retry_returns_existing_assistant_and_revision() -> None:
    """A repeated abort persistence with identical payload is a safe idempotent retry."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    answer_part_id = uuid.uuid4()
    generation_telemetry = GenerationTelemetry(
        part_telemetry={str(answer_part_id): PartTelemetry(source="answer")},
    )
    generation_result = aborted_generation_result(None)
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    persist_result = await persist_assistant_message(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        full_content="old partial",
        reasoning_content="",
        generation_request=None,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
        expected_revision=1,
    )

    retry_result = await persist_assistant_message(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        full_content="old partial",
        reasoning_content="",
        generation_request=None,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
        expected_revision=1,
    )

    assert persist_result.session_revision == 2
    assert retry_result.session_revision == 2
    assert retry_result.message == persist_result.message
    assert persist_result.evidence.persisted_step_kind == "abort_send_partial_persist"
    assert retry_result.evidence.persisted_step_kind == "abort_send_partial_persist"
    assert retry_result.evidence.replayed is True


@pytest.mark.asyncio
async def test_send_chat_message_abort_rejects_existing_assistant_after_later_revision() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    answer_part_id = uuid.uuid4()
    generation_telemetry = GenerationTelemetry(
        part_telemetry={str(answer_part_id): PartTelemetry(source="answer")},
    )
    session = await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await persist_assistant_message(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        message_id=assistant_message_id,
        parent_message_id=parent_message_id,
        full_content="old partial",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=generation_telemetry,
        expected_revision=1,
    )
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 3}))

    with pytest.raises(AppException) as exc_info:
        await persist_assistant_message(
            uow=uow,
            session_id=session_id,
            user_id=user_id,
            message_id=assistant_message_id,
            parent_message_id=parent_message_id,
            full_content="old partial",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=generation_telemetry,
            expected_revision=1,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
