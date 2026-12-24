"""Settlement of a stream whose provider reported a terminal failure.

Shared by send and continuation so both keep one order: persist the failed answer together with its
action, publish the persisted metadata, and only then release the held error frame.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Protocol

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, StreamMetadataEvent
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import CleanupOutcomeStatus
from filomesa.domain.value_objects.identifiers import DurationSeconds, MessageId, SessionId
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.durable_action_settlement import settle_claimed_action_fallback
from filomesa.usecase.chat.stream_abort_persistence import pending_resource_count
from filomesa.usecase.chat.stream_persistence import AssistantStreamState, run_bounded_cleanup
from filomesa.usecase.chat.stream_stop_registration import (
    resolve_stream_naturally_completed,
    resolve_stream_stop_failed,
)

PersistFailedAnswer = Callable[[], Awaitable[StreamMetadataEvent]]


class FailedStreamContext(Protocol):
    """The part of a send or continuation stream context that failure settlement needs."""

    uow: UnitOfWorkInterface
    session_id: SessionId
    assistant_message_id: MessageId
    abort_persist_timeout_seconds: DurationSeconds
    logger: logging.Logger
    stream_registry: ChatStreamRegistryInterface | None
    durable_action: DurableActionRecord | None
    heartbeat: DurableActionHeartbeat | None
    resource_supervisor: RuntimeResourceSupervisorInterface | None

    def begin_terminalization(self) -> None: ...  # pragma: no cover


async def _settle_provider_failure(
    ctx: FailedStreamContext, stream_state: AssistantStreamState, persist: PersistFailedAnswer
) -> StreamMetadataEvent | None:
    """Persist the failed answer, or close the action without one when it cannot be saved.

    A repeated attempt follows an interrupted one that may already have committed, so it only replays the
    save: the fallback would read an advanced revision as a corrupt graph.
    """
    ctx.begin_terminalization()
    may_fall_back = not stream_state.failure_settlement_started
    stream_state.failure_settlement_started = True
    stream_state.record_failure()
    metadata: StreamMetadataEvent | None = None
    try:
        metadata = await persist()
    except Exception:
        if not may_fall_back:
            raise
        ctx.logger.warning(
            "Failed to persist a provider-failed answer; session_id=%s assistant_message_id=%s",
            ctx.session_id,
            ctx.assistant_message_id,
            exc_info=True,
        )
        if ctx.durable_action is not None:
            await settle_claimed_action_fallback(
                uow=ctx.uow,
                action=ctx.durable_action,
                result={"status": "provider-failed"},
                resource_supervisor=ctx.resource_supervisor,
            )
    stream_state.failure_settled = True
    resolve_stream_naturally_completed(
        ctx.stream_registry, session_id=ctx.session_id, assistant_message_id=ctx.assistant_message_id
    )
    return metadata


async def finalize_failed_stream(
    ctx: FailedStreamContext, stream_state: AssistantStreamState, persist: PersistFailedAnswer
) -> AsyncGenerator[ChatStreamEvent]:
    """Settle the failure, then yield persisted metadata (if saved), the held error, and the done marker."""
    try:
        metadata = await _settle_provider_failure(ctx, stream_state, persist)
    except Exception:
        if stream_state.error_chunk is not None:
            yield stream_state.error_chunk
        raise
    if metadata is not None:
        yield metadata
    if stream_state.error_chunk is not None:
        yield stream_state.error_chunk
    if stream_state.done_chunk is not None:
        yield stream_state.done_chunk


async def settle_disconnected_failure(
    ctx: FailedStreamContext, stream_state: AssistantStreamState, persist: PersistFailedAnswer
) -> None:
    """Settle an observed failure whose consumer has gone; the disconnect does not turn it into a stop."""
    if stream_state.failure_settled:
        return
    message = f"session_id={ctx.session_id} assistant_message_id={ctx.assistant_message_id}"
    outcome = await run_bounded_cleanup(
        _settle_provider_failure(ctx, stream_state, persist),
        timeout_seconds=ctx.abort_persist_timeout_seconds,
        logger=ctx.logger,
        timeout_message="Timed out settling a provider-failed stream; session_id=%s assistant_message_id=%s",
        timeout_args=(ctx.session_id, ctx.assistant_message_id),
        resource_count=pending_resource_count(ctx.heartbeat),
        fatal_cause=f"Timed out settling a provider-failed stream; {message}",
        supervisor=ctx.resource_supervisor,
    )
    if outcome.status != CleanupOutcomeStatus.COMPLETE:
        resolve_stream_stop_failed(
            ctx.stream_registry,
            session_id=ctx.session_id,
            assistant_message_id=ctx.assistant_message_id,
            error=TimeoutError("Could not settle a provider-failed stream"),
        )
