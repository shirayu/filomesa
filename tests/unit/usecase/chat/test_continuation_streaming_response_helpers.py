"""Focused contracts for continuation stream response helpers."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import DatabaseErrorCode, ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat import continuation_streaming
from filomesa.usecase.chat.continuation_streaming_finalize import ContinuationStreamContext
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import LeaseLostError, StopRequestedError
from tests.factories import (
    make_session_revision,
    make_typed_double,
    make_wire_model_id,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class StartStopHeartbeat:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True


class Provider:
    def stream_chat_from_messages(self, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del kwargs

        async def stream() -> AsyncGenerator[ChatStreamEvent]:
            if _NEVER_YIELDS:
                yield event_from_sse_fixture("unreachable")

        return stream()


def _source_message(session_id: uuid.UUID, user_id: uuid.UUID, message_id: uuid.UUID) -> ChatMessage:
    return ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="prefix")],
        parent_chat_message_id=None,
    )


def _context(
    *,
    durable_action: Any | None = None,
    stream_registry: ChatStreamRegistryInterface | None = None,
    heartbeat: Any | None = None,
) -> ContinuationStreamContext:
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    source_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_message_id,
        user_id=user_id,
        expected_revision=make_session_revision(1),
        edited_content="prefix",
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        chat_prompt_config=None,
    )
    return ContinuationStreamContext(
        uow=StubUnitOfWork(),
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        request=request,
        source_message=_source_message(session_id, user_id, source_message_id),
        assistant_prefix="prefix",
        abort_persist_timeout_seconds=5,
        logger=logging.getLogger(__name__),
        stream_registry=stream_registry,
        has_images=False,
        durable_action=durable_action,
        heartbeat=heartbeat,
    )


def _provider_model() -> WireModelId:
    return make_wire_model_id()


def _provider() -> LLMProviderInterface:
    return make_typed_double(LLMProviderInterface, stream_chat_from_messages=Provider().stream_chat_from_messages)


@pytest.mark.asyncio
async def test_continuation_stream_provider_chunks_mark_stop_requested(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    ctx = _context()

    async def stop_requested(*args: Any, **kwargs: Any) -> str:
        del args, kwargs
        raise StopRequestedError

    monkeypatch.setattr(continuation_streaming, "next_chunk_or_stop", stop_requested)

    chunks = [
        chunk
        async for chunk in continuation_streaming._stream_provider_chunks(
            ctx,
            Provider().stream_chat_from_messages(),
            state,
            None,
        )
    ]

    assert chunks == []
    assert ctx.stop_was_requested is True


@pytest.mark.asyncio
async def test_continuation_heartbeat_helpers_start_and_stop_worker() -> None:
    heartbeat = StartStopHeartbeat()
    ctx = _context(heartbeat=heartbeat)

    continuation_streaming._start_heartbeat(ctx)
    await continuation_streaming._stop_heartbeat(ctx)

    assert heartbeat.started is True
    assert heartbeat.stopped is True


@pytest.mark.asyncio
async def test_continuation_happy_path_uses_stop_requested_finalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    ctx = _context()

    async def stop_after_provider(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        ctx.stop_was_requested = True
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")

    async def finalize(
        ctx_arg: ContinuationStreamContext, state_arg: AssistantStreamState
    ) -> AsyncGenerator[ChatStreamEvent]:
        assert ctx_arg is ctx
        assert state_arg is state
        yield event_from_sse_fixture("stop-done")

    monkeypatch.setattr(continuation_streaming, "_stream_provider_chunks", stop_after_provider)
    monkeypatch.setattr(continuation_streaming, "finalize_stopped_continuation", finalize)

    chunks = [
        chunk
        async for chunk in continuation_streaming._stream_happy_path(
            ctx,
            _provider(),
            [],
            "model",
            _provider_model(),
            ChatParams(),
            None,
            state,
            None,
        )
    ]

    assert chunks == [event_from_sse_fixture("stop-done")]


@pytest.mark.asyncio
async def test_continuation_happy_path_uses_provider_failed_finalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    assert state.capture(event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n'), None) is False
    ctx = _context()

    async def exhausted(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")

    async def finalize(
        ctx_arg: ContinuationStreamContext, state_arg: AssistantStreamState
    ) -> AsyncGenerator[ChatStreamEvent]:
        assert ctx_arg is ctx
        assert state_arg is state
        yield event_from_sse_fixture("failed-done")

    monkeypatch.setattr(continuation_streaming, "_stream_provider_chunks", exhausted)
    monkeypatch.setattr(continuation_streaming, "finalize_provider_failed_continuation", finalize)

    chunks = [
        chunk
        async for chunk in continuation_streaming._stream_happy_path(
            ctx,
            _provider(),
            [],
            "model",
            _provider_model(),
            ChatParams(),
            None,
            state,
            None,
        )
    ]

    assert chunks == [event_from_sse_fixture("failed-done")]


@pytest.mark.asyncio
async def test_continuation_happy_path_rejects_options_for_provider_without_capability() -> None:
    options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}})

    with pytest.raises(AppException) as error:
        async for _ in continuation_streaming._stream_happy_path(
            _context(),
            _provider(),
            [],
            "model",
            _provider_model(),
            ChatParams(),
            None,
            AssistantStreamState(),
            provider_request_options=options,
        ):
            pass

    assert error.value.error_code is ProviderErrorCode.REQUEST_OPTIONS_INVALID


@pytest.mark.asyncio
async def test_continuation_happy_path_dispatches_options_to_capable_provider() -> None:
    provider = MagicMock(spec=LLMProviderInterface)
    received_options: list[ProviderRequestOptions] = []

    def stream_with_options(*args: Any) -> AsyncGenerator[ChatStreamEvent]:
        received_options.append(args[-1])
        raise RuntimeError("request options dispatch reached")

    provider.supports_provider_request_options = True
    provider.stream_chat_with_request_options = stream_with_options
    options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}})

    with pytest.raises(RuntimeError, match="request options dispatch reached"):
        async for _ in continuation_streaming._stream_happy_path(
            _context(),
            provider,
            [],
            "model",
            _provider_model(),
            ChatParams(),
            None,
            AssistantStreamState(),
            provider_request_options=options,
        ):
            pass

    assert received_options == [options]


@pytest.mark.asyncio
async def test_continuation_response_generator_reports_lifecycle_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    ctx = _context(stream_registry=registry)

    async def fail_lifecycle(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise LeaseLostError

    monkeypatch.setattr(continuation_streaming, "_stream_happy_path", fail_lifecycle)

    with pytest.raises(AppException):
        await anext(
            continuation_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                None,
                AssistantStreamState(),
                None,
            )
        )

    registry.resolve_failed.assert_called_once()


@pytest.mark.asyncio
async def test_continuation_response_generator_propagates_persistence_failure_to_stream_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    ctx = _context(stream_registry=registry)

    async def fail_persistence(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persistence failed")

    monkeypatch.setattr(continuation_streaming, "_stream_happy_path", fail_persistence)

    with pytest.raises(AppException) as raised:
        await anext(
            continuation_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                None,
                AssistantStreamState(),
                None,
            )
        )

    assert raised.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    registry.resolve_failed.assert_called_once()


@pytest.mark.asyncio
async def test_continuation_response_generator_settles_after_unexpected_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    action = object()
    ctx = _context(durable_action=action, stream_registry=registry)
    settlements: list[dict[str, Any]] = []

    async def fail_unexpected(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise RuntimeError("provider failed")

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    monkeypatch.setattr(continuation_streaming, "_stream_happy_path", fail_unexpected)
    monkeypatch.setattr(continuation_streaming, "settle_claimed_action_fallback", settle)
    with pytest.raises(RuntimeError, match="provider failed"):
        await anext(
            continuation_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                None,
                AssistantStreamState(),
                None,
            )
        )

    assert settlements[0]["action"] is action
    registry.resolve_failed.assert_called_once()
