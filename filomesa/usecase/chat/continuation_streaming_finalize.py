"""Finalization helpers for continuation_streaming.py.

Split out to keep both files under the backend complexity/line-count limits;
the two are a single logical unit (mirrors send_chat_message_streaming.py /
send_chat_message_streaming_finalize.py's split for the same reason).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from functools import partial

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamMetadataEvent
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.identifiers import DurationSeconds, MessageId, SessionId
from filomesa.usecase.chat.continuation_content import merge_continuation_prefix_parts
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continuation_stream_metadata import build_persisted_metadata_chunk
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
from filomesa.usecase.chat.stream_abort_persistence import persist_aborted_continuation_partial
from filomesa.usecase.chat.stream_failure_persistence import finalize_failed_stream, settle_disconnected_failure
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_registration import (
    resolve_stream_naturally_completed,
    resolve_stream_stop_failed,
    resolve_stream_stop_persisted,
)


class ContinuationStreamContext:
    """Shared identity/config for one continuation stream, threaded through the
    finalization helpers below instead of closing over caller parameters directly.

    Not a Pydantic model: it carries interface/runtime handles (UnitOfWorkInterface,
    ChatStreamRegistryInterface, Logger), not serializable I/O-boundary data.
    """

    def __init__(
        self,
        *,
        uow: UnitOfWorkInterface,
        session_id: SessionId,
        assistant_message_id: MessageId,
        request: ContinueAssistantMessageUseCaseRequest,
        source_message: ChatMessage,
        assistant_prefix: str,
        abort_persist_timeout_seconds: DurationSeconds,
        logger: logging.Logger,
        stream_registry: ChatStreamRegistryInterface | None,
        has_images: bool,
        durable_action: DurableActionRecord | None,
        heartbeat: DurableActionHeartbeat | None,
        resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
    ) -> None:
        self.uow = uow
        self.session_id = session_id
        self.assistant_message_id = assistant_message_id
        self.request = request
        self.source_message = source_message
        self.assistant_prefix = assistant_prefix
        self.abort_persist_timeout_seconds = abort_persist_timeout_seconds
        self.logger = logger
        self.stream_registry = stream_registry
        self.has_images = has_images
        self.durable_action = durable_action
        self.heartbeat = heartbeat
        self.resource_supervisor = resource_supervisor
        self.stop_was_requested = False
        self.terminalization_started = False

    def begin_terminalization(self) -> None:
        self.terminalization_started = True
        if self.heartbeat is not None:
            self.heartbeat.begin_terminalization()


async def persist_stopped_continuation_partial(
    ctx: ContinuationStreamContext, stream_state: AssistantStreamState
) -> None:
    """Persist a stopped/cancelled continuation's partial and resolve the registry.

    Mirrors send_chat_message_streaming_finalize.persist_partial_and_resolve_stop's
    contract so continuation streams honor the same stop/finalize guarantee as send:
    the registry must resolve exactly once, whether or not there was a saveable
    partial to persist. A failure observed before the interruption keeps its own outcome.
    """
    if stream_state.stream_failed:
        await settle_disconnected_failure(
            ctx, stream_state, partial(_persist_answer, ctx, stream_state, delete_source=False)
        )
        return
    if not stream_state.has_saveable_partial():
        ctx.begin_terminalization()
        if ctx.durable_action is not None:
            await settle_claimed_action_fallback(
                uow=ctx.uow,
                action=ctx.durable_action,
                result={"status": "stopped", "partial": False},
                resource_supervisor=ctx.resource_supervisor,
            )
        resolve_stream_stop_persisted(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            session_revision=ctx.request.expected_revision,
            persisted=False,
        )
        return

    ctx.begin_terminalization()
    persist_result = await persist_aborted_continuation_partial(
        persist_continuation_message=partial(
            persist_continuation_message,
            uow=ctx.uow,
            durable_action=ctx.durable_action,
        ),
        stream_state=stream_state,
        request=ctx.request,
        source_message=ctx.source_message,
        assistant_prefix=ctx.assistant_prefix,
        timeout_seconds=ctx.abort_persist_timeout_seconds,
        logger=ctx.logger,
        heartbeat=ctx.heartbeat,
        resource_supervisor=ctx.resource_supervisor,
    )
    if persist_result is not None:
        resolve_stream_stop_persisted(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            session_revision=persist_result.session_revision,
            persisted=True,
        )
    else:
        resolve_stream_stop_failed(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            error=TimeoutError("Timed out persisting aborted continuation stream partial"),
        )


async def finalize_stopped_continuation(
    ctx: ContinuationStreamContext, stream_state: AssistantStreamState
) -> AsyncGenerator[ChatStreamEvent]:
    await persist_stopped_continuation_partial(ctx, stream_state)
    if stream_state.done_chunk is not None:
        yield stream_state.done_chunk


async def _persist_answer(
    ctx: ContinuationStreamContext, stream_state: AssistantStreamState, *, delete_source: bool
) -> StreamMetadataEvent:
    """Persist the prefix merged with the received answer and describe what was saved."""
    merged_content = merge_continuation_prefix_parts(ctx.assistant_prefix, stream_state.content)
    persist_result = await persist_continuation_message(
        uow=ctx.uow,
        request=ctx.request,
        source_message=ctx.source_message,
        full_content=merged_content.content,
        reasoning_content=f"{stream_state.reasoning}{merged_content.reasoning}",
        generation_request=stream_state.metadata.generation_request,
        generation_result=stream_state.metadata.generation_result,
        generation_telemetry=stream_state.metadata.generation_telemetry,
        delete_source_after_continue=delete_source,
        durable_action=ctx.durable_action,
    )
    return build_persisted_metadata_chunk(
        metadata=stream_state.metadata,
        persisted_message=persist_result.message,
        deleted_source_message_id=persist_result.deleted_source_message_id,
        session_revision=persist_result.session_revision,
        evidence=persist_result.evidence,
    )


async def finalize_provider_failed_continuation(
    ctx: ContinuationStreamContext, stream_state: AssistantStreamState
) -> AsyncGenerator[ChatStreamEvent]:
    """Save the failed continuation beside its source, which a failure never deletes."""
    persist = partial(_persist_answer, ctx, stream_state, delete_source=False)
    async for chunk in finalize_failed_stream(ctx, stream_state, persist):
        yield chunk


async def persist_completed_continuation(
    ctx: ContinuationStreamContext, stream_state: AssistantStreamState
) -> AsyncGenerator[ChatStreamEvent]:
    ctx.begin_terminalization()
    try:
        metadata = await _persist_answer(ctx, stream_state, delete_source=ctx.request.delete_source_after_continue)
    except AppException as error:
        if error.error_code not in {ChatErrorCode.SESSION_REVISION_CONFLICT, ChatErrorCode.GENERAL}:
            raise
        ctx.logger.warning(
            "Failed to persist completed continuation stream; "
            "session_id=%s source_message_id=%s assistant_message_id=%s",
            ctx.request.session_id,
            ctx.request.source_message_id,
            ctx.request.assistant_message_id,
            exc_info=True,
        )
        if ctx.durable_action is not None:
            await settle_claimed_action_fallback(
                uow=ctx.uow,
                action=ctx.durable_action,
                result={"status": "provider-failed"},
                resource_supervisor=ctx.resource_supervisor,
            )
        resolve_stream_stop_failed(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            error=error,
        )
        if stream_state.done_chunk is not None:
            yield stream_state.done_chunk
        return
    yield metadata
    if stream_state.done_chunk is not None:
        yield stream_state.done_chunk
    resolve_stream_naturally_completed(
        ctx.stream_registry, session_id=ctx.session_id, assistant_message_id=ctx.assistant_message_id
    )
