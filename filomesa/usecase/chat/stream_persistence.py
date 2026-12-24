"""Shared helpers for persisted assistant stream state."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable

from pydantic import BaseModel, ConfigDict

from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent, ProviderChunkEvent, StreamErrorEvent
from filomesa.domain.value_objects.durable_runtime_contract import CleanupOutcomeStatus
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationContextSelection,
    GenerationFailure,
    GenerationFailureSource,
    GenerationRequestSnapshot,
    GenerationResult,
    StreamFailurePhase,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.usecase.chat.continuation_stream_metadata import StreamMetadata, is_done_chunk, is_metadata_chunk

STREAM_FAILURE_PHASES = frozenset(phase.value for phase in StreamFailurePhase)


class AssistantStreamState:
    """Accumulate assistant stream data without holding a transaction."""

    def __init__(
        self,
        context_selection: GenerationContextSelection | None = None,
        chat_prompt_config: ChatPromptConfig | None = None,
        requested_generation: GenerationRequestSnapshot | None = None,
    ) -> None:
        self.requested_generation = requested_generation
        self.metadata = StreamMetadata(context_selection, chat_prompt_config)
        self.content_parts: list[str] = []
        self.reasoning_parts: list[str] = []
        self.pending_content = ""
        self.error_chunk: StreamErrorEvent | None = None
        self.failure_settlement_started = False
        self.failure_settled = False
        self.done_chunk: ChatStreamEvent | None = None

    def capture(self, chunk: ChatStreamEvent, chat_prompt_config: ChatPromptConfig | None) -> bool:
        """Capture a typed provider event and report whether it should be yielded."""
        self.metadata.capture(chunk, chat_prompt_config)
        if isinstance(chunk, StreamErrorEvent):
            # Held back until settlement: a consumer stops reading at the error frame.
            self.error_chunk = self.error_chunk or chunk
            return False
        if is_done_chunk(chunk):
            self.done_chunk = chunk
            return False
        if not isinstance(chunk, ProviderChunkEvent):
            return not is_metadata_chunk(chunk)
        content_delta = "".join(choice.delta.content or "" for choice in chunk.choices)
        reasoning_delta = "".join(choice.delta.reasoning_content or "" for choice in chunk.choices)
        if content_delta:
            self.content_parts.append(content_delta)
        if reasoning_delta:
            self.reasoning_parts.append(reasoning_delta)
        if chunk.pending_content is not None:
            self.pending_content = chunk.pending_content
        if not content_delta and not reasoning_delta:
            return False
        return True

    @property
    def content(self) -> str:
        return f"{''.join(self.content_parts)}{self.pending_content}"

    @property
    def reasoning(self) -> str:
        return "".join(self.reasoning_parts)

    @property
    def stream_failed(self) -> bool:
        return self.error_chunk is not None

    def has_saveable_partial(self) -> bool:
        return bool(self.content.strip() or self.reasoning.strip())

    def has_unsaved_outcome(self) -> bool:
        return self.stream_failed or self.has_saveable_partial()

    def record_failure(self) -> None:
        """Describe the observed failure in the metadata that is persisted and published."""
        if self.error_chunk is None:
            return
        error = self.error_chunk.data.error
        phase = (error.context or {}).get("phase")
        failure = GenerationFailure(
            source=GenerationFailureSource.SERVER_OBSERVED,
            error_id=error.error_id,
            error_code=error.error_code,
            phase=StreamFailurePhase(phase) if isinstance(phase, str) and phase in STREAM_FAILURE_PHASES else None,
        )
        result = self.metadata.generation_result or GenerationResult()
        self.metadata.generation_result = result.model_copy(update={"failure": failure})
        self.metadata.ensure_generation_request(self.requested_generation)


def aborted_generation_result(generation_result: GenerationResult | None) -> GenerationResult:
    """Return generation result metadata normalized for user/client abort."""
    if generation_result is None:
        return GenerationResult(finish_reason=FinishReason.ABORTED)
    return generation_result.model_copy(update={"finish_reason": FinishReason.ABORTED})


class CleanupOutcome[T](BaseModel):
    """Product of cleanup status and observed re-cancellation, primary result preserved.

    stream.cleanup-product: all six (status x recancelled) combinations preserve the
    primary result and cancellation count; the cleanup status/recancel pair below is
    recorded only as secondary information alongside it.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    primary: T | None
    status: CleanupOutcomeStatus
    recancelled: bool


async def run_bounded_cleanup[T](
    awaitable: Awaitable[T],
    *,
    timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    timeout_message: str,
    timeout_args: tuple[object, ...],
    resource_count: int,
    fatal_cause: str,
    supervisor: RuntimeResourceSupervisorInterface | None,
) -> CleanupOutcome[T]:
    """Run bounded cleanup and report the full cleanup product.

    stream.resource-fatal: when the cleanup deadline is reached (status is TIMEOUT) and
    provider/heartbeat/registry/cleanup-task resources are still outstanding
    (resource_count != 0), emit fatal_cause to the process supervisor exactly once. Only
    the producer handoff is owned here; unready/exit/process-result consumption belongs
    to mandatory-recovery-readiness-process-result-plan.
    """
    outcome = await _run_cleanup_outcome(
        awaitable,
        timeout_seconds=timeout_seconds,
        logger=logger,
        timeout_message=timeout_message,
        timeout_args=timeout_args,
    )
    if outcome.status == CleanupOutcomeStatus.TIMEOUT and resource_count != 0 and supervisor is not None:
        supervisor.emit_runtime_resource_fatal(cause=fatal_cause)
    return outcome


async def _run_cleanup_outcome[T](
    awaitable: Awaitable[T],
    *,
    timeout_seconds: DurationSeconds,
    logger: logging.Logger,
    timeout_message: str,
    timeout_args: tuple[object, ...],
) -> CleanupOutcome[T]:
    owner = asyncio.current_task()
    entry_cancellation_count = _suspend_cancellation(owner)
    guarded_task = asyncio.ensure_future(asyncio.wait_for(awaitable, timeout=float(timeout_seconds)))
    recancelled = [False]
    try:
        primary = await _await_guarded_cleanup(guarded_task, owner, recancelled, logger)
        return CleanupOutcome(primary=primary, status=CleanupOutcomeStatus.COMPLETE, recancelled=recancelled[0])
    except TimeoutError:
        logger.warning(timeout_message, *timeout_args)
        return CleanupOutcome(primary=None, status=CleanupOutcomeStatus.TIMEOUT, recancelled=recancelled[0])
    except asyncio.CancelledError:
        logger.warning("Bounded stream cleanup was cancelled")
        return CleanupOutcome(primary=None, status=CleanupOutcomeStatus.FAILURE, recancelled=recancelled[0])
    except Exception:
        logger.warning("Bounded stream cleanup failed", exc_info=True)
        return CleanupOutcome(primary=None, status=CleanupOutcomeStatus.FAILURE, recancelled=recancelled[0])
    finally:
        _restore_cancellation(owner, entry_cancellation_count, recancelled[0])


def _suspend_cancellation(owner: asyncio.Task[object] | None) -> int:
    cancellation_count = owner.cancelling() if owner is not None else 0
    if owner is not None:
        for _ in range(cancellation_count):
            owner.uncancel()
    return cancellation_count


async def _await_guarded_cleanup[T](
    guarded_task: asyncio.Future[T],
    owner: asyncio.Task[object] | None,
    recancelled: list[bool],
    logger: logging.Logger,
) -> T | None:
    while True:
        try:
            return await asyncio.shield(guarded_task)  # lint: shield-timeout-exempt - task wraps wait_for
        except asyncio.CancelledError:
            if guarded_task.done():
                logger.warning("Bounded stream cleanup was cancelled")
                return _resolve_finished_guarded_task(guarded_task)
            recancelled[0] = True
            if owner is not None:
                owner.uncancel()


def _resolve_finished_guarded_task[T](guarded_task: asyncio.Future[T]) -> T | None:
    if guarded_task.cancelled():
        return None
    error = guarded_task.exception()
    if error is not None:
        raise error
    return guarded_task.result()


def _restore_cancellation(
    owner: asyncio.Task[object] | None,
    entry_cancellation_count: int,
    recancelled: bool,
) -> None:
    if owner is None:
        return
    while owner.cancelling():
        owner.uncancel()
    for _ in range(max(entry_cancellation_count, int(recancelled))):
        owner.cancel()
