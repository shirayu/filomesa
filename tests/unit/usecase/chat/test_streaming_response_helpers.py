"""Focused contracts for send/continuation stream response helpers."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.usecase.chat import send_chat_message_streaming
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import LeaseLostError, StopRequestedError
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.factories import (
    make_session_revision,
    make_typed_double,
    make_wire_model_id,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


class StartStopHeartbeat:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.terminalized = False

    def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    def begin_terminalization(self) -> None:
        self.terminalized = True


class Provider:
    def stream_chat_from_messages(self, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del kwargs

        async def stream() -> AsyncGenerator[ChatStreamEvent]:
            if _NEVER_YIELDS:
                yield event_from_sse_fixture("unreachable")

        return stream()


def _send_context(
    *, durable_action: Any | None = None, stream_registry: ChatStreamRegistryInterface | None = None
) -> StreamContext:
    return StreamContext(
        uow=StubUnitOfWork(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        parent_message_id=uuid.uuid4(),
        user_message_evidence=make_persisted_mutation_evidence(
            session_id=uuid.uuid4(),
            session_revision=make_session_revision(1),
            mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
        ),
        abort_persist_timeout_seconds=5,
        logger=logging.getLogger(__name__),
        stream_registry=stream_registry,
        has_images=False,
        durable_action=durable_action,
        heartbeat=None,
    )


def _provider_model() -> WireModelId:
    return make_wire_model_id()


def _provider() -> LLMProviderInterface:
    return make_typed_double(LLMProviderInterface, stream_chat_from_messages=Provider().stream_chat_from_messages)


@pytest.mark.asyncio
async def test_send_stream_provider_chunks_mark_stop_requested(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    ctx = _send_context()

    async def stop_requested(*args: Any, **kwargs: Any) -> str:
        del args, kwargs
        raise StopRequestedError

    monkeypatch.setattr(send_chat_message_streaming, "next_chunk_or_stop", stop_requested)

    chunks = [
        chunk
        async for chunk in send_chat_message_streaming._stream_provider_chunks(
            ctx,
            Provider().stream_chat_from_messages(),
            state,
        )
    ]

    assert chunks == []
    assert ctx.stop_was_requested is True


@pytest.mark.asyncio
async def test_send_heartbeat_helpers_start_and_stop_worker() -> None:
    heartbeat = StartStopHeartbeat()
    ctx = _send_context()
    ctx.heartbeat = heartbeat  # pyright: ignore[reportAttributeAccessIssue] # test double for helper branch

    send_chat_message_streaming._start_heartbeat(ctx)
    await send_chat_message_streaming._stop_heartbeat(ctx)

    assert heartbeat.started is True
    assert heartbeat.stopped is True


@pytest.mark.asyncio
async def test_send_happy_path_uses_stop_requested_finalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    ctx = _send_context()

    async def stop_after_provider(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        ctx.stop_was_requested = True
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")

    async def finalize(ctx_arg: StreamContext, state_arg: AssistantStreamState) -> AsyncGenerator[ChatStreamEvent]:
        assert ctx_arg is ctx
        assert state_arg is state
        yield event_from_sse_fixture("stop-done")

    monkeypatch.setattr(send_chat_message_streaming, "_stream_provider_chunks", stop_after_provider)
    monkeypatch.setattr(send_chat_message_streaming, "finalize_stop_requested_stream", finalize)

    chunks = [
        chunk
        async for chunk in send_chat_message_streaming.stream_happy_path(
            ctx,
            _provider(),
            [],
            "model",
            _provider_model(),
            ChatParams(),
            state,
            None,
        )
    ]

    assert chunks == [event_from_sse_fixture("stop-done")]


@pytest.mark.asyncio
async def test_send_happy_path_uses_provider_failed_finalizer(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    assert state.capture(event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n'), None) is False
    ctx = _send_context()

    async def exhausted(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")

    async def finalize(ctx_arg: StreamContext, state_arg: AssistantStreamState) -> AsyncGenerator[ChatStreamEvent]:
        assert ctx_arg is ctx
        assert state_arg is state
        yield event_from_sse_fixture("failed-done")

    monkeypatch.setattr(send_chat_message_streaming, "_stream_provider_chunks", exhausted)
    monkeypatch.setattr(send_chat_message_streaming, "finalize_provider_failed_stream", finalize)

    chunks = [
        chunk
        async for chunk in send_chat_message_streaming.stream_happy_path(
            ctx,
            _provider(),
            [],
            "model",
            _provider_model(),
            ChatParams(),
            state,
            None,
        )
    ]

    assert chunks == [event_from_sse_fixture("failed-done")]


@pytest.mark.asyncio
async def test_send_response_generator_reports_lifecycle_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    ctx = _send_context(stream_registry=registry)

    async def fail_lifecycle(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise LeaseLostError

    monkeypatch.setattr(send_chat_message_streaming, "stream_happy_path", fail_lifecycle)

    with pytest.raises(AppException):
        await anext(
            send_chat_message_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                AssistantStreamState(),
                None,
            )
        )

    registry.resolve_failed.assert_called_once()


@pytest.mark.asyncio
async def test_send_response_generator_propagates_persistence_failure_to_stream_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    ctx = _send_context(stream_registry=registry)

    async def fail_persistence(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persistence failed")

    monkeypatch.setattr(send_chat_message_streaming, "stream_happy_path", fail_persistence)

    with pytest.raises(AppException) as raised:
        await anext(
            send_chat_message_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                AssistantStreamState(),
                None,
            )
        )

    assert raised.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    registry.resolve_failed.assert_called_once()


@pytest.mark.asyncio
async def test_send_response_generator_settles_and_persists_partial_after_unexpected_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    action = object()
    ctx = _send_context(durable_action=action, stream_registry=registry)
    state = AssistantStreamState()
    state.content_parts.append("partial")
    settlements: list[dict[str, Any]] = []
    persisted: list[AssistantStreamState] = []

    async def fail_unexpected(*args: Any, **kwargs: Any) -> AsyncGenerator[ChatStreamEvent]:
        del args, kwargs
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("unreachable")
        raise RuntimeError("provider failed")

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    async def persist_partial(ctx_arg: StreamContext, state_arg: AssistantStreamState) -> None:
        del ctx_arg
        persisted.append(state_arg)

    monkeypatch.setattr(send_chat_message_streaming, "stream_happy_path", fail_unexpected)
    monkeypatch.setattr(send_chat_message_streaming, "settle_claimed_action_fallback", settle)
    monkeypatch.setattr(send_chat_message_streaming, "persist_partial_and_resolve_stop", persist_partial)
    with pytest.raises(RuntimeError, match="provider failed"):
        await anext(
            send_chat_message_streaming._response_generator(
                ctx,
                _provider(),
                [],
                "model",
                _provider_model(),
                ChatParams(),
                state,
                None,
            )
        )

    assert settlements[0]["action"] is action
    assert persisted == [state]
    registry.resolve_failed.assert_called_once()
