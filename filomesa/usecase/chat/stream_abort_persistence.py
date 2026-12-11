"""Helpers for saving aborted assistant stream partials."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.provider_content import split_provider_content_parts
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.identifiers import (
    DurationSeconds,
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.usecase.chat.continuation_content import ContinuationContentMergeResult
from filomesa.usecase.chat.continuation_content import merge_continuation_prefix_parts as merge_prefix_parts
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.stream_persistence import (
    AssistantStreamState,
    aborted_generation_result,
    run_bounded_cleanup,
)
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedAssistantMessageResult,
    PersistedContinuationMessageResult,
)

# stream.resource-fatal counts the bounded cleanup task itself as one outstanding
# resource whenever it times out; a still-running heartbeat worker adds one more.
_CLEANUP_TASK_RESOURCE_COUNT = 1


def _pending_resource_count(heartbeat: DurableActionHeartbeat | None) -> int:
    heartbeat_count = heartbeat.active_worker_count if heartbeat is not None else 0
    return _CLEANUP_TASK_RESOURCE_COUNT + heartbeat_count


PersistAssistantMessage = Callable[
    ...,
    Awaitable[PersistedAssistantMessageResult],
]
PersistContinuationMessage = Callable[
    ...,
    Awaitable[PersistedContinuationMessageResult],
]


async def persist_aborted_send_partial(
    *,
    persist_assistant_message: PersistAssistantMessage,
    stream_state: AssistantStreamState,
    session_id: SessionId,
    user_id: UserId,
    assistant_message_id: MessageId,
    parent_message_id: MessageId,
    timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    expected_revision: SessionRevision,
    heartbeat: DurableActionHeartbeat | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> PersistedAssistantMessageResult | None:
    """Persist a cancelled send stream partial, bounded by timeout.

    Returns the persisted result on success, or None if persistence failed or timed out.
    The stop/finalize API contract (docs/frontend/architecture/chat/streaming.md) depends on
    this return value to know whether the partial actually committed before responding.
    """
    content_parts = split_provider_content_parts(stream_state.content)
    fatal_cause = (
        f"Timed out persisting aborted send stream partial; "
        f"session_id={session_id} assistant_message_id={assistant_message_id}"
    )
    try:
        outcome = await run_bounded_cleanup(
            persist_assistant_message(
                session_id=session_id,
                user_id=user_id,
                message_id=assistant_message_id,
                parent_message_id=parent_message_id,
                full_content=content_parts.answer,
                reasoning_content=f"{stream_state.reasoning}{content_parts.reasoning}",
                generation_request=stream_state.metadata.generation_request,
                generation_result=aborted_generation_result(stream_state.metadata.generation_result),
                generation_telemetry=stream_state.metadata.generation_telemetry,
                expected_revision=expected_revision,
            ),
            timeout_seconds=timeout_seconds,
            logger=logger,
            timeout_message=(
                "Timed out persisting aborted send stream partial; "
                "session_id=%s assistant_message_id=%s timeout_seconds=%.3f"
            ),
            timeout_args=(session_id, assistant_message_id, timeout_seconds),
            resource_count=_pending_resource_count(heartbeat),
            fatal_cause=fatal_cause,
            supervisor=resource_supervisor,
        )
        return outcome.primary
    except AppException:
        logger.warning(
            "Failed to persist aborted send stream partial; session_id=%s assistant_message_id=%s",
            session_id,
            assistant_message_id,
            exc_info=True,
        )
        return None


async def persist_aborted_continuation_partial(
    *,
    persist_continuation_message: PersistContinuationMessage,
    stream_state: AssistantStreamState,
    request: ContinueAssistantMessageUseCaseRequest,
    source_message: ChatMessage,
    assistant_prefix: str,
    timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    heartbeat: DurableActionHeartbeat | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> PersistedContinuationMessageResult | None:
    """Persist a cancelled continuation stream partial, bounded by timeout.

    Returns the persisted result on success, or None if persistence failed or timed
    out. The stop/finalize API contract (docs/frontend/architecture/chat/streaming.md)
    depends on this return value to know whether the partial actually committed
    before responding, mirroring persist_aborted_send_partial's contract.
    """
    merged_content = merge_prefix_parts(assistant_prefix, stream_state.content)
    return await _persist_aborted_continuation_partial(
        persist_continuation_message=persist_continuation_message,
        stream_state=stream_state,
        request=request,
        source_message=source_message,
        merged_content=merged_content,
        timeout_seconds=timeout_seconds,
        logger=logger,
        heartbeat=heartbeat,
        resource_supervisor=resource_supervisor,
    )


async def _persist_aborted_continuation_partial(
    *,
    persist_continuation_message: PersistContinuationMessage,
    stream_state: AssistantStreamState,
    request: ContinueAssistantMessageUseCaseRequest,
    source_message: ChatMessage,
    merged_content: ContinuationContentMergeResult,
    timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    heartbeat: DurableActionHeartbeat | None = None,
    resource_supervisor: RuntimeResourceSupervisorInterface | None = None,
) -> PersistedContinuationMessageResult | None:
    fatal_cause = (
        f"Timed out persisting aborted continuation stream partial; "
        f"session_id={request.session_id} source_message_id={request.source_message_id} "
        f"assistant_message_id={request.assistant_message_id}"
    )
    try:
        outcome = await run_bounded_cleanup(
            persist_continuation_message(
                request=request,
                source_message=source_message,
                full_content=merged_content.content,
                reasoning_content=f"{stream_state.reasoning}{merged_content.reasoning}",
                generation_request=stream_state.metadata.generation_request,
                generation_result=aborted_generation_result(stream_state.metadata.generation_result),
                generation_telemetry=stream_state.metadata.generation_telemetry,
                delete_source_after_continue=False,
            ),
            timeout_seconds=timeout_seconds,
            logger=logger,
            timeout_message=(
                "Timed out persisting aborted continuation stream partial; "
                "session_id=%s source_message_id=%s assistant_message_id=%s timeout_seconds=%.3f"
            ),
            timeout_args=(request.session_id, request.source_message_id, request.assistant_message_id, timeout_seconds),
            resource_count=_pending_resource_count(heartbeat),
            fatal_cause=fatal_cause,
            supervisor=resource_supervisor,
        )
        return outcome.primary
    except AppException:
        logger.warning(
            "Failed to persist aborted continuation stream partial; "
            "session_id=%s source_message_id=%s assistant_message_id=%s",
            request.session_id,
            request.source_message_id,
            request.assistant_message_id,
            exc_info=True,
        )
        return None
