"""Focused contracts for send/continuation stream finalization helpers."""

from __future__ import annotations

import logging
import uuid
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import DoneEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat import (
    continuation_streaming_finalize,
    send_chat_message_streaming_finalize,
    stream_failure_persistence,
)
from filomesa.usecase.chat.continuation_streaming_finalize import (
    ContinuationStreamContext,
    finalize_provider_failed_continuation,
    finalize_stopped_continuation,
    persist_completed_continuation,
)
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_streaming_finalize import (
    StreamContext,
    finalize_provider_failed_stream,
    finalize_stop_requested_stream,
)
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.factories import (
    make_session_revision,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class RecordingHeartbeat:
    def __init__(self) -> None:
        self.terminalized = False

    def begin_terminalization(self) -> None:
        self.terminalized = True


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


def _source_message(session_id: uuid.UUID, user_id: uuid.UUID, message_id: uuid.UUID) -> ChatMessage:
    return ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="prefix")],
        parent_chat_message_id=None,
    )


def _continuation_context(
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


@pytest.mark.asyncio
async def test_send_stop_requested_finalizer_yields_done_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    state.done_chunk = DoneEvent()
    persisted: list[AssistantStreamState] = []

    async def persist_partial(ctx: StreamContext, stream_state: AssistantStreamState) -> None:
        del ctx
        persisted.append(stream_state)

    monkeypatch.setattr(send_chat_message_streaming_finalize, "persist_partial_and_resolve_stop", persist_partial)

    chunks = [chunk async for chunk in finalize_stop_requested_stream(_send_context(), state)]

    assert persisted == [state]
    assert chunks == [DoneEvent()]


@pytest.mark.asyncio
async def test_send_stop_requested_finalizer_omits_missing_done_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()

    async def persist_partial(ctx: StreamContext, stream_state: AssistantStreamState) -> None:
        del ctx, stream_state

    monkeypatch.setattr(send_chat_message_streaming_finalize, "persist_partial_and_resolve_stop", persist_partial)

    chunks = [chunk async for chunk in finalize_stop_requested_stream(_send_context(), state)]

    assert chunks == []


@pytest.mark.asyncio
async def test_send_provider_failed_finalizer_falls_back_when_the_answer_cannot_be_saved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = AssistantStreamState()
    error = event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n')
    assert state.capture(error, None) is False
    state.done_chunk = DoneEvent()
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    action = object()
    settlements: list[dict[str, Any]] = []

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    async def fail_persist(**kwargs: Any) -> object:
        del kwargs
        raise AppException(ChatErrorCode.GENERAL, "persist failed")

    monkeypatch.setattr(send_chat_message_streaming_finalize, "persist_assistant_message", fail_persist)
    monkeypatch.setattr(stream_failure_persistence, "settle_claimed_action_fallback", settle)

    chunks = [
        chunk
        async for chunk in finalize_provider_failed_stream(
            _send_context(durable_action=action, stream_registry=registry), state
        )
    ]

    assert chunks == [error, DoneEvent()]
    assert settlements[0]["action"] is action
    assert settlements[0]["result"] == {"status": "provider-failed"}
    registry.resolve_naturally_completed.assert_called_once()


def test_continuation_context_terminalization_notifies_heartbeat() -> None:
    heartbeat = RecordingHeartbeat()
    ctx = _continuation_context(heartbeat=heartbeat)

    ctx.begin_terminalization()

    assert ctx.terminalization_started is True
    assert heartbeat.terminalized is True


@pytest.mark.asyncio
async def test_continuation_stop_finalizer_yields_done_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    state.done_chunk = DoneEvent()
    persisted: list[AssistantStreamState] = []

    async def persist_partial(ctx: ContinuationStreamContext, stream_state: AssistantStreamState) -> None:
        del ctx
        persisted.append(stream_state)

    monkeypatch.setattr(continuation_streaming_finalize, "persist_stopped_continuation_partial", persist_partial)

    chunks = [chunk async for chunk in finalize_stopped_continuation(_continuation_context(), state)]

    assert persisted == [state]
    assert chunks == [DoneEvent()]


@pytest.mark.asyncio
async def test_continuation_stop_finalizer_omits_missing_done_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()

    async def persist_partial(ctx: ContinuationStreamContext, stream_state: AssistantStreamState) -> None:
        del ctx, stream_state

    monkeypatch.setattr(continuation_streaming_finalize, "persist_stopped_continuation_partial", persist_partial)

    chunks = [chunk async for chunk in finalize_stopped_continuation(_continuation_context(), state)]

    assert chunks == []


@pytest.mark.asyncio
async def test_continuation_provider_failed_finalizer_falls_back_when_the_answer_cannot_be_saved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = AssistantStreamState()
    error = event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n')
    assert state.capture(error, None) is False
    state.done_chunk = DoneEvent()
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    action = object()
    settlements: list[dict[str, Any]] = []

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    async def fail_persist(**kwargs: Any) -> object:
        del kwargs
        raise AppException(ChatErrorCode.GENERAL, "persist failed")

    monkeypatch.setattr(continuation_streaming_finalize, "persist_continuation_message", fail_persist)
    monkeypatch.setattr(stream_failure_persistence, "settle_claimed_action_fallback", settle)

    chunks = [
        chunk
        async for chunk in finalize_provider_failed_continuation(
            _continuation_context(durable_action=action, stream_registry=registry),
            state,
        )
    ]

    assert chunks == [error, DoneEvent()]
    assert settlements[0]["action"] is action
    assert settlements[0]["result"] == {"status": "provider-failed"}
    registry.resolve_naturally_completed.assert_called_once()


@pytest.mark.asyncio
async def test_completed_continuation_failure_settles_durable_action_and_yields_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = AssistantStreamState()
    state.content_parts.append("partial")
    state.done_chunk = DoneEvent()
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    action = object()
    settlements: list[dict[str, Any]] = []
    error = AppException(ChatErrorCode.GENERAL, "persist failed")

    async def fail_persist(**kwargs: Any) -> object:
        del kwargs
        raise error

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    monkeypatch.setattr(continuation_streaming_finalize, "persist_continuation_message", fail_persist)
    monkeypatch.setattr(continuation_streaming_finalize, "settle_claimed_action_fallback", settle)

    chunks = [
        chunk
        async for chunk in persist_completed_continuation(
            _continuation_context(durable_action=action, stream_registry=registry),
            state,
        )
    ]

    assert chunks == [DoneEvent()]
    assert settlements[0]["action"] is action
    assert settlements[0]["result"] == {"status": "provider-failed"}
    registry.resolve_failed.assert_called_once()


@pytest.mark.asyncio
async def test_completed_continuation_failure_omits_missing_done_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    state = AssistantStreamState()
    state.content_parts.append("partial")
    registry = MagicMock(spec=ChatStreamRegistryInterface)
    error = AppException(ChatErrorCode.GENERAL, "persist failed")

    async def fail_persist(**kwargs: Any) -> object:
        del kwargs
        raise error

    monkeypatch.setattr(continuation_streaming_finalize, "persist_continuation_message", fail_persist)

    chunks = [
        chunk
        async for chunk in persist_completed_continuation(
            _continuation_context(stream_registry=registry),
            state,
        )
    ]

    assert chunks == []
    registry.resolve_failed.assert_called_once()
