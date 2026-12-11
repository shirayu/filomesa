"""Tests for request-scoped error context propagation."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from uuid import UUID

import pytest
from starlette.requests import Request

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.chat_stream_event import (
    ChatStreamEvent,
    DoneEvent,
    ProviderChunkEvent,
    StreamErrorEvent,
)
from filomesa.infrastructure.error_context import (
    ErrorRuntimeContext,
    get_current_error_runtime_context,
    get_or_create_error_runtime_context,
    stream_chat_with_error_context,
    stream_with_error_context,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


def _request() -> Request:
    return Request({"type": "http", "path": "/api/test", "headers": []})


def test_runtime_context_adds_identifiers_not_available_at_first_boundary() -> None:
    request = _request()
    occurrence = ErrorOccurrenceContext(
        error_id=UUID("11111111-1111-4111-8111-111111111111"),
        timestamp="2026-01-01T00:00:00+00:00",
    )
    request.state.error_runtime_context = ErrorRuntimeContext(occurrence, debug_enabled=True)

    context = get_or_create_error_runtime_context(
        request,
        request_correlation_id=UUID("22222222-2222-4222-8222-222222222222"),
        action_id=UUID("33333333-3333-4333-8333-333333333333"),
        session_id=UUID("44444444-4444-4444-8444-444444444444"),
    )

    assert context.debug_enabled is True
    assert context.occurrence.error_id == occurrence.error_id
    assert context.occurrence.request_correlation_id == UUID("22222222-2222-4222-8222-222222222222")
    assert context.occurrence.action_id == UUID("33333333-3333-4333-8333-333333333333")
    assert context.occurrence.session_id == UUID("44444444-4444-4444-8444-444444444444")
    assert request.state.error_occurrence_context == context.occurrence


def test_existing_occurrence_is_reused_when_runtime_context_is_created() -> None:
    request = _request()
    occurrence = ErrorOccurrenceContext(
        error_id=UUID("11111111-1111-4111-8111-111111111111"),
        timestamp="2026-01-01T00:00:00+00:00",
    )
    request.state.error_occurrence_context = occurrence

    context = get_or_create_error_runtime_context(request)

    assert context.occurrence is occurrence
    assert context.debug_enabled is False


@pytest.mark.asyncio
async def test_chat_stream_serializes_application_failure_and_terminates_once() -> None:
    context = ErrorRuntimeContext(
        ErrorOccurrenceContext(
            error_id=UUID("11111111-1111-4111-8111-111111111111"),
            timestamp="2026-01-01T00:00:00+00:00",
        ),
        debug_enabled=False,
    )

    async def completion() -> AsyncGenerator[ChatStreamEvent]:
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persistence failed")

    chunks = [chunk async for chunk in stream_chat_with_error_context(completion(), context)]

    assert isinstance(chunks[0], ProviderChunkEvent)
    assert isinstance(chunks[1], StreamErrorEvent)
    assert chunks[1].data.error.error_code == "error.database.constraintViolation"
    assert sum(isinstance(chunk, DoneEvent) for chunk in chunks) == 1


@pytest.mark.asyncio
async def test_chat_stream_passes_provider_error_and_done_frames_without_reconversion() -> None:
    context = ErrorRuntimeContext(
        ErrorOccurrenceContext(
            error_id=UUID("11111111-1111-4111-8111-111111111111"),
            timestamp="2026-01-01T00:00:00+00:00",
        ),
        debug_enabled=False,
    )
    provider_error = event_from_sse_fixture('data: {"error":{"error_code":"provider.failure"}}\n\n')
    provider_done = event_from_sse_fixture("data: [DONE]\n\n")

    async def completion() -> AsyncGenerator[ChatStreamEvent]:
        yield provider_error
        yield provider_done

    assert [chunk async for chunk in stream_chat_with_error_context(completion(), context)] == [
        provider_error,
        provider_done,
    ]


@pytest.mark.asyncio
async def test_chat_stream_does_not_append_a_second_done_frame_after_provider_done() -> None:
    context = ErrorRuntimeContext(
        ErrorOccurrenceContext(
            error_id=UUID("11111111-1111-4111-8111-111111111111"),
            timestamp="2026-01-01T00:00:00+00:00",
        ),
        debug_enabled=False,
    )

    async def completion() -> AsyncGenerator[ChatStreamEvent]:
        yield DoneEvent()
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "after done")

    chunks = [chunk async for chunk in stream_chat_with_error_context(completion(), context)]
    assert sum(isinstance(chunk, DoneEvent) for chunk in chunks) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapper", [stream_with_error_context, stream_chat_with_error_context])
async def test_stream_restores_caller_context_and_closes_in_another_task(
    wrapper: Callable[[AsyncGenerator[ChatStreamEvent], ErrorRuntimeContext], AsyncGenerator[ChatStreamEvent]],
) -> None:
    context = ErrorRuntimeContext(ErrorOccurrenceContext.create(), debug_enabled=False)
    before = get_current_error_runtime_context()
    closed_with = None
    event = DoneEvent()

    async def completion() -> AsyncGenerator[ChatStreamEvent]:
        nonlocal closed_with
        try:
            assert get_current_error_runtime_context() is context
            yield event
        finally:
            closed_with = get_current_error_runtime_context()

    stream = wrapper(completion(), context)
    assert await anext(stream) is event
    assert get_current_error_runtime_context() is before

    async def close_stream() -> None:
        await stream.aclose()
        assert get_current_error_runtime_context() is before

    await asyncio.create_task(close_stream())
    assert closed_with is context
