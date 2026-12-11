"""Contract tests for the detached durable response producer."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncGenerator, Coroutine
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode, ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat import send_chat_message_streaming, send_chat_message_streaming_detached
from filomesa.usecase.chat.send_chat_message_streaming_detached import (
    _handle_lifecycle_error,
    _handle_terminal_transport_error,
    _handle_unexpected_error,
    _run_response_producer,
    _StreamDeliveryBuffer,
    detached_durable_response_generator,
    log_unhandled_producer_error,
)
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import LeaseLostError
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


class RecordingSupervisor:
    """Run submitted producer work under the test's event loop."""

    def __init__(self) -> None:
        self.tasks: list[asyncio.Task[Any]] = []

    def submit(self, name: str, coro: Coroutine[Any, Any, Any]) -> str:
        self.tasks.append(asyncio.create_task(coro))
        return name

    async def join(self) -> None:
        await asyncio.gather(*self.tasks, return_exceptions=True)


class InjectingSupervisor:
    def submit(self, name: str, coro: Any) -> str:
        del name
        frame = coro.cr_frame
        assert frame is not None
        delivery = frame.f_locals["delivery"]
        assert isinstance(delivery, _StreamDeliveryBuffer)
        asyncio.create_task(delivery.finish())
        coro.close()
        return "durable-chat-stream-producer"


def _context() -> StreamContext:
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
        stream_registry=None,
        has_images=False,
        durable_action=None,
        heartbeat=None,
    )


@pytest.mark.asyncio
async def test_detached_producer_forwards_chunks_and_finishes_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def happy_path(*_: object):
        yield event_from_sse_fixture("first")
        yield event_from_sse_fixture("second")

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", happy_path)
    supervisor = RecordingSupervisor()
    ctx = _context()

    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=ctx,
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    assert [chunk async for chunk in completion] == [
        event_from_sse_fixture("first"),
        event_from_sse_fixture("second"),
    ]
    await supervisor.join()


@pytest.mark.asyncio
async def test_overflow_stops_delivery_but_not_provider_consumption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    consumed: list[str] = []

    async def happy_path(*_: object):
        for index in range(130):
            chunk = f"frame-{index}"
            consumed.append(chunk)
            yield event_from_sse_fixture(chunk)

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", happy_path)
    supervisor = RecordingSupervisor()
    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    delivered: list[object] = []
    with pytest.raises(AppException):
        async for chunk in completion:
            delivered.append(chunk)
    await supervisor.join()
    assert len(delivered) == 128
    assert consumed == [f"frame-{index}" for index in range(130)]


@pytest.mark.asyncio
async def test_send_stream_happy_path_rejects_options_for_provider_without_capability() -> None:
    options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}})

    with pytest.raises(AppException) as error:
        async for _ in send_chat_message_streaming.stream_happy_path(
            _context(),
            MagicMock(spec=LLMProviderInterface),
            [],
            "model",
            make_wire_model_id(),
            ChatParams(),
            AssistantStreamState(),
            provider_request_options=options,
        ):
            pass

    assert error.value.error_code is ProviderErrorCode.REQUEST_OPTIONS_INVALID


@pytest.mark.asyncio
async def test_send_stream_happy_path_dispatches_options_to_capable_provider() -> None:
    provider = MagicMock(spec=LLMProviderInterface)
    received_options: list[ProviderRequestOptions] = []

    def stream_with_options(*args: Any) -> AsyncGenerator[ChatStreamEvent]:
        received_options.append(args[-1])
        raise RuntimeError("request options dispatch reached")

    provider.supports_provider_request_options = True
    provider.stream_chat_with_request_options = stream_with_options
    options = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "en"}})

    with pytest.raises(RuntimeError, match="request options dispatch reached"):
        async for _ in send_chat_message_streaming.stream_happy_path(
            _context(),
            provider,
            [],
            "model",
            make_wire_model_id(),
            ChatParams(),
            AssistantStreamState(),
            provider_request_options=options,
        ):
            pass

    assert received_options == [options]


@pytest.mark.asyncio
async def test_detached_consumer_ignores_non_stream_items() -> None:
    completion = detached_durable_response_generator(
        supervisor=make_typed_double(BackgroundTaskSupervisorInterface, submit=InjectingSupervisor().submit),
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    assert [chunk async for chunk in completion] == []


@pytest.mark.asyncio
async def test_detached_producer_propagates_lifecycle_failure_to_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_path(*_: object):
        if _NEVER_YIELDS:
            yield "unreachable"
        raise LeaseLostError()

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", failing_path)
    failures: list[BaseException] = []

    def resolve_failure(*_: object, error: BaseException, **__: object) -> None:
        failures.append(error)

    monkeypatch.setattr(
        "filomesa.usecase.chat.send_chat_message_streaming_detached.resolve_stream_stop_failed", resolve_failure
    )
    supervisor = RecordingSupervisor()
    ctx = _context()

    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=ctx,
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    with pytest.raises(LeaseLostError):
        await anext(completion)
    await supervisor.join()
    assert len(failures) == 1
    assert isinstance(failures[0], LeaseLostError)


@pytest.mark.asyncio
async def test_detached_producer_persists_partial_before_propagating_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def cancelled_path(*_: object):
        if _NEVER_YIELDS:
            yield "unreachable"
        raise asyncio.CancelledError()

    persisted: list[AssistantStreamState] = []

    async def persist_partial(ctx: StreamContext, state: AssistantStreamState) -> None:
        persisted.append(state)

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", cancelled_path)
    monkeypatch.setattr(
        "filomesa.usecase.chat.send_chat_message_streaming_detached.persist_partial_and_resolve_stop",
        persist_partial,
    )
    supervisor = RecordingSupervisor()
    state = AssistantStreamState()
    state.content_parts.append("partial")

    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=state,
        control_frame=None,
    )

    with pytest.raises(asyncio.CancelledError):
        await anext(completion)
    await supervisor.join()
    assert persisted == [state]


@pytest.mark.asyncio
async def test_detached_producer_forwards_unexpected_provider_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_path(*_: object):
        if _NEVER_YIELDS:
            yield "unreachable"
        raise RuntimeError("provider failed")

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", failing_path)
    supervisor = RecordingSupervisor()

    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    with pytest.raises(RuntimeError, match="provider failed"):
        await anext(completion)
    await supervisor.join()


@pytest.mark.asyncio
async def test_detached_producer_forwards_persistence_failure_to_stream_consumer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_path(*_: object):
        if _NEVER_YIELDS:
            yield "unreachable"
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persistence failed")

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", failing_path)
    supervisor = RecordingSupervisor()

    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=AssistantStreamState(),
        control_frame=None,
    )

    with pytest.raises(AppException) as raised:
        await anext(completion)
    await supervisor.join()

    assert raised.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION


@pytest.mark.asyncio
async def test_detached_producer_handles_generator_exit_before_reraising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def generator_exit_path(*_: object):
        if _NEVER_YIELDS:
            yield "unreachable"
        raise GeneratorExit

    persisted: list[AssistantStreamState] = []

    async def persist_partial(ctx: StreamContext, state: AssistantStreamState) -> None:
        del ctx
        persisted.append(state)

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", generator_exit_path)
    monkeypatch.setattr(
        "filomesa.usecase.chat.send_chat_message_streaming_detached.persist_partial_and_resolve_stop",
        persist_partial,
    )
    state = AssistantStreamState()
    state.content_parts.append("partial")

    with pytest.raises(GeneratorExit):
        await _run_response_producer(
            delivery=_StreamDeliveryBuffer(),
            ctx=_context(),
            provider=MagicMock(spec=LLMProviderInterface),
            ordered_history=[],
            model_name="model",
            model_reference=make_wire_model_id(),
            params=ChatParams(),
            stream_state=state,
            control_frame=None,
        )

    assert persisted == [state]


@pytest.mark.asyncio
async def test_terminal_transport_error_does_not_queue_after_downstream_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    persisted: list[AssistantStreamState] = []

    async def persist_partial(ctx: StreamContext, state: AssistantStreamState) -> None:
        del ctx
        persisted.append(state)

    monkeypatch.setattr(send_chat_message_streaming_detached, "persist_partial_and_resolve_stop", persist_partial)
    delivery = _StreamDeliveryBuffer()
    await delivery.close()
    state = AssistantStreamState()
    state.content_parts.append("partial")

    await _handle_terminal_transport_error(_context(), state, delivery, RuntimeError("closed"))

    assert persisted == [state]
    assert await delivery.next_item() is None


@pytest.mark.asyncio
async def test_lifecycle_error_does_not_queue_after_downstream_closed() -> None:
    delivery = _StreamDeliveryBuffer()
    await delivery.close()

    await _handle_lifecycle_error(_context(), delivery, LeaseLostError())

    assert await delivery.next_item() is None


@pytest.mark.asyncio
async def test_unexpected_error_settles_durable_action_without_queueing_after_downstream_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    action = DurableActionRecord.model_construct()
    ctx = _context()
    ctx.durable_action = action
    settlements: list[dict[str, Any]] = []
    delivery = _StreamDeliveryBuffer()
    await delivery.close()

    async def settle(**kwargs: Any) -> None:
        settlements.append(kwargs)

    monkeypatch.setattr(send_chat_message_streaming_detached, "settle_claimed_action_fallback", settle)

    await _handle_unexpected_error(ctx, delivery, RuntimeError("provider failed"))

    assert settlements[0]["action"] is action
    assert await delivery.next_item() is None


def test_log_unhandled_producer_error_records_exc_info() -> None:
    logger = MagicMock(spec=logging.Logger)
    error = RuntimeError("producer failed")

    log_unhandled_producer_error(error, logger)

    logger.error.assert_called_once()
    assert logger.error.call_args.kwargs["exc_info"][1] is error
