"""Transport-neutral propagation of request error context through async work."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Any

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, DoneEvent
from filomesa.domain.value_objects.identifiers import ActionId, RequestCorrelationId, SessionId


class ErrorRuntimeContext:
    """Occurrence context plus server-side diagnostic policy for one request."""

    def __init__(self, occurrence: ErrorOccurrenceContext, *, debug_enabled: bool) -> None:
        self.occurrence = occurrence
        self.debug_enabled = debug_enabled


_CURRENT_ERROR_CONTEXT: ContextVar[ErrorRuntimeContext | None] = ContextVar(
    "current_error_runtime_context", default=None
)


def is_error_debug_enabled(settings: Any) -> bool:
    """Enable diagnostics only for the exact server-side development setting."""
    environment = getattr(settings, "environment", None)
    environment_value = getattr(environment, "value", environment)
    return environment_value == "development" and getattr(settings, "error_debug_details_enabled", False) is True


def get_or_create_error_runtime_context(
    request: Request,
    *,
    request_correlation_id: RequestCorrelationId | None = None,
    action_id: ActionId | None = None,
    session_id: SessionId | None = None,
) -> ErrorRuntimeContext:
    """Create or retrieve the single occurrence context stored on a request."""
    runtime_context = getattr(request.state, "error_runtime_context", None)
    if isinstance(runtime_context, ErrorRuntimeContext):
        occurrence = runtime_context.occurrence
        updates = {
            name: value
            for name, value in {
                "request_correlation_id": request_correlation_id,
                "action_id": action_id,
                "session_id": session_id,
            }.items()
            if value is not None and getattr(occurrence, name) is None
        }
        if updates:
            occurrence = occurrence.model_copy(update=updates)
            runtime_context = ErrorRuntimeContext(occurrence, debug_enabled=runtime_context.debug_enabled)
            request.state.error_occurrence_context = occurrence
            request.state.error_runtime_context = runtime_context
        return runtime_context

    occurrence = getattr(request.state, "error_occurrence_context", None)
    if not isinstance(occurrence, ErrorOccurrenceContext):
        occurrence = ErrorOccurrenceContext.create(
            request_correlation_id=request_correlation_id,
            action_id=action_id,
            session_id=session_id,
        )
        request.state.error_occurrence_context = occurrence

    try:
        settings = request.app.state.settings
    except AttributeError, KeyError:
        settings = None
    runtime_context = ErrorRuntimeContext(
        occurrence,
        debug_enabled=is_error_debug_enabled(settings),
    )
    request.state.error_runtime_context = runtime_context
    return runtime_context


def get_current_error_runtime_context() -> ErrorRuntimeContext | None:
    """Return the context inherited by the currently running async task."""
    return _CURRENT_ERROR_CONTEXT.get()


def get_current_error_occurrence_context() -> ErrorOccurrenceContext | None:
    """Return the occurrence inherited by the currently running async task."""
    runtime_context = get_current_error_runtime_context()
    return runtime_context.occurrence if runtime_context is not None else None


def bind_error_runtime_context(context: ErrorRuntimeContext) -> Token[ErrorRuntimeContext | None]:
    """Bind a request context to provider and stream work."""
    return _CURRENT_ERROR_CONTEXT.set(context)


def ensure_current_error_runtime_context() -> ErrorRuntimeContext:
    """Create an occurrence for request-less service calls that still emit logs."""
    current = get_current_error_runtime_context()
    if current is not None:
        return current
    context = ErrorRuntimeContext(ErrorOccurrenceContext.create(), debug_enabled=False)
    _CURRENT_ERROR_CONTEXT.set(context)
    return context


def reset_error_runtime_context(token: Token[ErrorRuntimeContext | None]) -> None:
    """Restore the caller's context after a request or stream finishes."""
    _CURRENT_ERROR_CONTEXT.reset(token)


@contextmanager
def _bound_error_context(context: ErrorRuntimeContext) -> Generator[None]:
    """Bind the context for one step that is awaited within a single task Context.

    Generators must not hold a binding across ``yield``: the consumer, or asyncio
    when it finalizes an abandoned stream, may resume them in a different Context
    where the token cannot be reset.
    """
    token = bind_error_runtime_context(context)
    try:
        yield
    finally:
        reset_error_runtime_context(token)


async def stream_with_error_context[T](
    completion: AsyncGenerator[T],
    context: ErrorRuntimeContext,
) -> AsyncGenerator[T]:
    """Keep occurrence identity available for every stream event and terminal error."""
    try:
        while True:
            with _bound_error_context(context):
                try:
                    chunk = await anext(completion)
                except StopAsyncIteration:
                    return
            yield chunk
    finally:
        with _bound_error_context(context):
            await completion.aclose()


async def stream_chat_with_error_context(
    completion: AsyncGenerator[ChatStreamEvent],
    context: ErrorRuntimeContext,
) -> AsyncGenerator[ChatStreamEvent]:
    """Represent send/continuation application failures after the stream starts.

    Provider-generated events pass through unchanged. The chat stream producers
    retain the provider DONE marker until persistence succeeds, so an escaped
    application failure owns the terminal error frame and DONE marker here.
    """
    done_emitted = False
    try:
        while True:
            with _bound_error_context(context):
                try:
                    event = await anext(completion)
                except StopAsyncIteration:
                    break
            yield event
            done_emitted = done_emitted or _contains_done_marker(event)
    except AppException as error:
        from filomesa.infrastructure.providers.streaming_error_serializer import (
            format_stream_error,
            get_streaming_error_type,
        )

        with _bound_error_context(context):
            error_frame = format_stream_error(error, get_streaming_error_type(error))
        yield error_frame
        if not done_emitted:
            yield DoneEvent()
    finally:
        with _bound_error_context(context):
            await completion.aclose()


def _contains_done_marker(event: ChatStreamEvent) -> bool:
    """Return whether an event is the terminal DONE marker."""
    return isinstance(event, DoneEvent)


class ErrorContextMiddleware:
    """Create and bind the occurrence context before dependencies run."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        context = get_or_create_error_runtime_context(request)
        token = bind_error_runtime_context(context)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_error_runtime_context(token)
