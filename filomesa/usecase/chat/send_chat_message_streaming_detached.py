"""Detached durable send stream response producer."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import AsyncGenerator

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.background_task_supervisor import BackgroundTaskSupervisorInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.durable_action_contract import DurableControlFrame
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext, persist_partial_and_resolve_stop
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_lifecycle import HeartbeatFailedError, LeaseLostError
from filomesa.usecase.chat.stream_stop_registration import resolve_stream_stop_failed

MAX_QUEUED_STREAM_FRAMES = 128
MAX_QUEUED_STREAM_PAYLOAD_BYTES = 1024 * 1024


class _StreamDeliveryBuffer:
    """Bound queued stream payload while keeping terminal state out of the queue."""

    def __init__(
        self,
        *,
        max_queued_frames: int = MAX_QUEUED_STREAM_FRAMES,
        max_queued_payload_bytes: int = MAX_QUEUED_STREAM_PAYLOAD_BYTES,
    ) -> None:
        if max_queued_frames <= 0 or max_queued_payload_bytes <= 0:
            raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "Stream delivery limits must be positive")
        self._items: deque[ChatStreamEvent] = deque()
        self._max_queued_frames = max_queued_frames
        self._max_queued_payload_bytes = max_queued_payload_bytes
        self.queued_payload_bytes = 0
        self._condition = asyncio.Condition()
        self._terminal = False
        self.terminal_error: BaseException | None = None
        self.accepting = True
        self.downstream_closed = False

    @property
    def queued_frame_count(self) -> int:
        return len(self._items)

    @property
    def terminal_set(self) -> bool:
        return self._terminal

    async def offer(self, chunk: ChatStreamEvent) -> bool:
        async with self._condition:
            if not self.accepting:
                return False
            payload_bytes = len(chunk.model_dump_json().encode("utf-8"))
            if (
                payload_bytes > self._max_queued_payload_bytes
                or len(self._items) >= self._max_queued_frames
                or self.queued_payload_bytes + payload_bytes > self._max_queued_payload_bytes
            ):
                self.terminal_error = AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "Chat stream delivery capacity exceeded",
                )
                self.accepting = False
                self._terminal = True
                self._condition.notify_all()
                return False
            self._items.append(chunk)
            self.queued_payload_bytes += payload_bytes
            self._condition.notify_all()
            return True

    async def finish(self, error: BaseException | None = None) -> None:
        async with self._condition:
            self.accepting = False
            if self.downstream_closed:
                return
            if self.terminal_error is None:
                self.terminal_error = error
            self._terminal = True
            self._condition.notify_all()

    async def close(self) -> None:
        async with self._condition:
            self.downstream_closed = True
            self.accepting = False
            self._items.clear()
            self.queued_payload_bytes = 0
            self._terminal = True
            self._condition.notify_all()

    async def next_item(self) -> ChatStreamEvent | None:
        async with self._condition:
            while not self._items and not self._terminal:
                await self._condition.wait()
            if self._items:
                chunk = self._items.popleft()
                self.queued_payload_bytes -= len(chunk.model_dump_json().encode("utf-8"))
                return chunk
            if self.terminal_error is not None:
                raise self.terminal_error
            return None


async def _run_response_producer(
    *,
    delivery: _StreamDeliveryBuffer,
    ctx: StreamContext,
    provider: LLMProviderInterface,
    ordered_history: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    stream_state: AssistantStreamState,
    control_frame: DurableControlFrame | None,
    provider_request_options: ProviderRequestOptions | None = None,
) -> None:
    from filomesa.usecase.chat.send_chat_message_streaming import stream_happy_path

    try:
        async for chunk in stream_happy_path(
            ctx,
            provider,
            ordered_history,
            model_name,
            model_reference,
            params,
            stream_state,
            control_frame,
            provider_request_options,
        ):
            await delivery.offer(chunk)
    except asyncio.CancelledError as error:
        await _handle_terminal_transport_error(ctx, stream_state, delivery, error)
        raise
    except GeneratorExit as error:
        await _handle_terminal_transport_error(ctx, stream_state, delivery, error)
        raise
    except (LeaseLostError, HeartbeatFailedError) as error:
        await _handle_lifecycle_error(ctx, delivery, error)
    except Exception as error:
        await _handle_unexpected_error(ctx, delivery, error)
    finally:
        await _finish_producer(ctx, stream_state, delivery)


async def detached_durable_response_generator(
    *,
    supervisor: BackgroundTaskSupervisorInterface,
    ctx: StreamContext,
    provider: LLMProviderInterface,
    ordered_history: list[ProviderMessage],
    model_name: str,
    model_reference: WireModelId,
    params: ChatParams,
    stream_state: AssistantStreamState,
    control_frame: DurableControlFrame | None,
    provider_request_options: ProviderRequestOptions | None = None,
) -> AsyncGenerator[ChatStreamEvent]:
    delivery = _StreamDeliveryBuffer()
    supervisor.submit(
        "durable-chat-stream-producer",
        _run_response_producer(
            delivery=delivery,
            ctx=ctx,
            provider=provider,
            ordered_history=ordered_history,
            model_name=model_name,
            model_reference=model_reference,
            params=params,
            provider_request_options=provider_request_options,
            stream_state=stream_state,
            control_frame=control_frame,
        ),
    )
    try:
        while True:
            item = await delivery.next_item()
            if item is None:
                return
            yield item
    finally:
        await delivery.close()


async def _persist_partial_for_terminal_producer(ctx: StreamContext, stream_state: AssistantStreamState) -> None:
    if not ctx.terminalization_started and stream_state.has_saveable_partial():
        ctx.begin_terminalization()
        await persist_partial_and_resolve_stop(ctx, stream_state)


async def _handle_terminal_transport_error(
    ctx: StreamContext,
    stream_state: AssistantStreamState,
    delivery: _StreamDeliveryBuffer,
    error: BaseException,
) -> None:
    try:
        await _persist_partial_for_terminal_producer(ctx, stream_state)
    except Exception as persistence_error:
        await delivery.finish(persistence_error)
        _resolve_producer_failure(ctx, persistence_error)
        return
    await delivery.finish(error)


async def _handle_lifecycle_error(
    ctx: StreamContext,
    delivery: _StreamDeliveryBuffer,
    error: BaseException,
) -> None:
    _resolve_producer_failure(ctx, error)
    await delivery.finish(error)


async def _handle_unexpected_error(
    ctx: StreamContext,
    delivery: _StreamDeliveryBuffer,
    error: Exception,
) -> None:
    ctx.logger.exception("Chat stream finalization failed")
    if ctx.durable_action is not None and not ctx.terminalization_started:
        await settle_claimed_action_fallback(
            uow=ctx.uow,
            action=ctx.durable_action,
            result={"status": "provider-failed"},
            resource_supervisor=ctx.resource_supervisor,
        )
    _resolve_producer_failure(ctx, error)
    await delivery.finish(error)


async def _finish_producer(
    ctx: StreamContext,
    stream_state: AssistantStreamState,
    delivery: _StreamDeliveryBuffer,
) -> None:
    cleanup_error: Exception | None = None
    try:
        await _persist_partial_for_terminal_producer(ctx, stream_state)
    except Exception as error:
        cleanup_error = error

    try:
        await _stop_heartbeat(ctx)
    except Exception as error:
        if cleanup_error is None:
            cleanup_error = error
        else:
            ctx.logger.error(
                "Chat stream heartbeat cleanup failed after partial persistence failed",
                exc_info=(type(error), error, error.__traceback__),
            )

    if cleanup_error is not None:
        if not delivery.terminal_set:
            await delivery.finish(cleanup_error)
            _resolve_producer_failure(ctx, cleanup_error)
        else:
            log_unhandled_producer_error(cleanup_error, ctx.logger)
        return

    await delivery.finish()


async def _stop_heartbeat(ctx: StreamContext) -> None:
    if ctx.heartbeat is not None:
        await ctx.heartbeat.stop()


def _resolve_producer_failure(ctx: StreamContext, error: BaseException) -> None:
    resolve_stream_stop_failed(
        ctx.stream_registry,
        session_id=ctx.session_id,
        assistant_message_id=ctx.assistant_message_id,
        error=error,
    )


def log_unhandled_producer_error(error: BaseException, logger: logging.Logger) -> None:
    logger.error("Detached chat stream producer failed", exc_info=(type(error), error, error.__traceback__))
