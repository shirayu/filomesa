"""Stream finalization helpers for send_chat_message_streaming.

Split out from send_chat_message_streaming.py to keep both files under the
backend line-count limit; the two are a single logical unit (see
build_response_generator's docstring context).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from functools import partial

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.provider_content import split_provider_content_parts
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamMetadataEvent
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.generation_record import GenerationContextSelection
from filomesa.domain.value_objects.identifiers import DurationSeconds, MessageId, SessionId, SessionRevision, UserId
from filomesa.usecase.chat.continuation_stream_metadata import build_persisted_metadata_chunk
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from filomesa.usecase.chat.stream_abort_persistence import persist_aborted_send_partial
from filomesa.usecase.chat.stream_failure_persistence import finalize_failed_stream, settle_disconnected_failure
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.chat.stream_stop_registration import (
    resolve_stream_naturally_completed,
    resolve_stream_stop_failed,
    resolve_stream_stop_persisted,
)
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence


class StreamContext:
    """Shared identity/config for one send-message stream, threaded through the
    finalization helpers below instead of closing over caller parameters directly.

    Not a Pydantic model: it carries interface/runtime handles (UnitOfWorkInterface,
    ChatStreamRegistryInterface, Logger), not serializable I/O-boundary data.
    """

    def __init__(
        self,
        *,
        uow: UnitOfWorkInterface,
        session_id: SessionId,
        user_id: UserId,
        assistant_message_id: MessageId,
        parent_message_id: MessageId,
        user_message_evidence: PersistedMutationExecutionEvidence,
        abort_persist_timeout_seconds: DurationSeconds,
        logger: logging.Logger,
        stream_registry: ChatStreamRegistryInterface | None,
        has_images: bool,
        durable_action: DurableActionRecord | None,
        heartbeat: DurableActionHeartbeat | None,
        resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
        context_selection: GenerationContextSelection | None = None,
        chat_prompt_config: ChatPromptConfig | None = None,
    ) -> None:
        self.uow = uow
        self.session_id = session_id
        self.user_id = user_id
        self.assistant_message_id = assistant_message_id
        self.parent_message_id = parent_message_id
        self.user_message_evidence = user_message_evidence
        self.abort_persist_timeout_seconds = abort_persist_timeout_seconds
        self.logger = logger
        self.stream_registry = stream_registry
        self.has_images = has_images
        self.durable_action = durable_action
        self.heartbeat = heartbeat
        self.resource_supervisor = resource_supervisor
        self.context_selection = context_selection
        self.chat_prompt_config = chat_prompt_config
        self.stop_was_requested = False
        self.terminalization_started = False

    def begin_terminalization(self) -> None:
        self.terminalization_started = True
        if self.heartbeat is not None:
            self.heartbeat.begin_terminalization()

    def assistant_persist_expected_revision(self) -> SessionRevision:
        if self.durable_action is not None:
            return self.durable_action.opened_revision
        return self.user_message_evidence.session_revision


async def persist_partial_and_resolve_stop(ctx: StreamContext, stream_state: AssistantStreamState) -> None:
    """Persist accumulated partial content and notify the stop-request awaiter.

    Shared by the stop-requested (self-initiated break) and CancelledError
    (client-disconnect) paths so both report the same completion outcome
    through the stream registry. A failure observed before the interruption keeps its own outcome.
    """
    if stream_state.stream_failed:
        await settle_disconnected_failure(ctx, stream_state, partial(_persist_answer, ctx, stream_state))
        return
    persist_bound = partial(
        persist_assistant_message,
        uow=ctx.uow,
        durable_action=ctx.durable_action,
    )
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
            session_revision=ctx.user_message_evidence.session_revision,
            persisted=False,
        )
        return

    ctx.begin_terminalization()
    persist_result = await persist_aborted_send_partial(
        persist_assistant_message=persist_bound,
        stream_state=stream_state,
        session_id=ctx.session_id,
        user_id=ctx.user_id,
        assistant_message_id=ctx.assistant_message_id,
        parent_message_id=ctx.parent_message_id,
        timeout_seconds=ctx.abort_persist_timeout_seconds,
        logger=ctx.logger,
        expected_revision=ctx.assistant_persist_expected_revision(),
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
            error=TimeoutError("Timed out persisting aborted send stream partial"),
        )


async def _persist_answer(ctx: StreamContext, stream_state: AssistantStreamState) -> StreamMetadataEvent:
    """Persist the full received answer with its action and describe what was saved."""
    content_parts = split_provider_content_parts(stream_state.content)
    persist_result = await persist_assistant_message(
        uow=ctx.uow,
        durable_action=ctx.durable_action,
        session_id=ctx.session_id,
        user_id=ctx.user_id,
        message_id=ctx.assistant_message_id,
        parent_message_id=ctx.parent_message_id,
        full_content=content_parts.answer,
        reasoning_content=f"{stream_state.reasoning}{content_parts.reasoning}",
        generation_request=stream_state.metadata.generation_request,
        generation_result=stream_state.metadata.generation_result,
        generation_telemetry=stream_state.metadata.generation_telemetry,
        expected_revision=ctx.assistant_persist_expected_revision(),
    )
    return build_persisted_metadata_chunk(
        metadata=stream_state.metadata,
        persisted_message=persist_result.message,
        deleted_source_message_id=None,
        session_revision=persist_result.session_revision,
        evidence=persist_result.evidence,
        evidence_by_step=(ctx.user_message_evidence,),
    )


async def persist_completed_stream(
    ctx: StreamContext,
    stream_state: AssistantStreamState,
) -> AsyncGenerator[ChatStreamEvent]:
    """Persist a normally-finished stream's full content and yield the resulting
    metadata/done chunks."""
    ctx.begin_terminalization()
    yield await _persist_answer(ctx, stream_state)
    if stream_state.done_chunk is not None:
        yield stream_state.done_chunk
    resolve_stream_naturally_completed(
        ctx.stream_registry, session_id=ctx.session_id, assistant_message_id=ctx.assistant_message_id
    )


async def finalize_stop_requested_stream(
    ctx: StreamContext, stream_state: AssistantStreamState
) -> AsyncGenerator[ChatStreamEvent]:
    """Persist the partial for a stop-requested stream and yield its done chunk, if any.

    Unlike a client disconnect, the original HTTP response must still complete normally
    here: the stop API caller is already waiting on the same persisted outcome through
    the registry, so this stream must not surface as a transport error.
    """
    await persist_partial_and_resolve_stop(ctx, stream_state)
    if stream_state.done_chunk is not None:
        yield stream_state.done_chunk


async def finalize_provider_failed_stream(
    ctx: StreamContext, stream_state: AssistantStreamState
) -> AsyncGenerator[ChatStreamEvent]:
    """Save the failed answer and yield its metadata before the held error frame."""
    async for chunk in finalize_failed_stream(ctx, stream_state, partial(_persist_answer, ctx, stream_state)):
        yield chunk
