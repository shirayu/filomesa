"""Persistence for assistant continuation messages."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import partial

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision
from filomesa.usecase.chat.continuation_message_commands import (
    build_continuation_message,
    ensure_continuation_payload_identity,
    persist_continuation_command,
    persist_settled_replacement,
)
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_action_settlement import terminalize_claimed_action
from filomesa.usecase.common.chat import get_existing_message_in_session, get_session_for_user
from filomesa.usecase.common.decision_series import ensure_decision_series_after
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedContinuationMessageResult,
    PersistedMessageMutationResult,
    PersistedMutationExecutionContext,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import (
    execute_retry_noop_claimed_message_mutation,
    execute_retry_noop_message_mutation,
)


def _continuation_execution_context(
    generation_result: GenerationResult | None,
) -> PersistedMutationExecutionContext:
    if generation_result is not None and generation_result.finish_reason == FinishReason.ABORTED:
        return PersistedMutationExecutionContext(
            mutation_id=PersistedMutationId.ABORT_PARTIAL,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_ABORT_ACTION,
            persisted_step_kind=PersistedMutationStepKind.ABORT_CONTINUATION_PARTIAL_PERSIST,
            evidence_source=PersistedMutationRevisionBatonSource.HISTORY_RECOVERY,
            stream_kind=PersistedMutationStreamKind.CONTINUATION,
        )
    return PersistedMutationExecutionContext(
        mutation_id=PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_CONTINUE_API,
        persisted_step_kind=PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST,
        evidence_source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
    )


async def _execute_continuation_mutation(
    *,
    execution: PersistedMutationExecutionContext,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    request: ContinueAssistantMessageUseCaseRequest,
    continuation_message: ChatMessage,
    existing_message: ChatMessage | None,
    payload_identity_provider: Callable[[ChatMessage, ChatMessage], ChatMessage],
    command: Callable[[], Awaitable[ChatMessage]],
    settled_command: Callable[[SessionRevision], Awaitable[ChatMessage]],
    deleted_source_message_id: MessageId | None,
    durable_action: DurableActionRecord | None,
) -> PersistedMessageMutationResult:
    if deleted_source_message_id is not None and durable_action is None:
        return await execute_retry_noop_claimed_message_mutation(
            execution,
            uow=uow,
            session=session,
            expected_revision=request.expected_revision,
            existing_message=existing_message,
            candidate_message=continuation_message,
            message_id=request.assistant_message_id,
            payload_identity_provider=payload_identity_provider,
            command=settled_command,
            deleted_source_message_id=deleted_source_message_id,
        )
    return await execute_retry_noop_message_mutation(
        execution,
        uow=uow,
        session=session,
        expected_revision=request.expected_revision,
        existing_message=existing_message,
        candidate_message=continuation_message,
        message_id=request.assistant_message_id,
        payload_identity_provider=payload_identity_provider,
        command=command,
        deleted_source_message_id=deleted_source_message_id,
        durable_action_id=durable_action.action_id if durable_action is not None else None,
    )


def _verify_source_delete_replay(
    result: PersistedMessageMutationResult,
    request: ContinueAssistantMessageUseCaseRequest,
    deleted_source_message_id: MessageId | None,
) -> None:
    if deleted_source_message_id is not None and result.message.deleted_source_message_id != request.source_message_id:
        raise AppException(
            ChatErrorCode.MESSAGE_NOT_FOUND,
            "Continuation source delete proof is not available for this replay.",
        )


async def _terminalize_continuation_action(
    uow: UnitOfWorkInterface,
    durable_action: DurableActionRecord,
    result: PersistedMessageMutationResult,
    generation_result: GenerationResult | None,
) -> None:
    await terminalize_claimed_action(
        uow=uow,
        action=durable_action,
        revision=result.session_revision,
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=result.message.id,
        result={
            "status": "persisted",
            "partial": generation_result is not None and generation_result.finish_reason == FinishReason.ABORTED,
        },
    )


async def _persist_continuation_in_uow(
    *,
    uow: UnitOfWorkInterface,
    request: ContinueAssistantMessageUseCaseRequest,
    continuation_message: ChatMessage,
    generation_result: GenerationResult | None,
    delete_source_after_continue: bool,
    durable_action: DurableActionRecord | None,
    deleted_source_message_id: MessageId | None,
) -> PersistedMessageMutationResult:
    session = await get_session_for_user(uow.chat_session_query, request.session_id, request.user_id)
    existing_message = await get_existing_message_in_session(uow, request.assistant_message_id, request.session_id)
    await ensure_decision_series_after(uow, request.session_id, [continuation_message])
    payload_identity_provider = partial(ensure_continuation_payload_identity, request=request)
    command = partial(
        persist_continuation_command,
        uow=uow,
        request=request,
        continuation_message=continuation_message,
        delete_source_after_continue=delete_source_after_continue,
    )
    settled_command = partial(
        persist_settled_replacement,
        uow=uow,
        session=session,
        request=request,
        continuation_message=continuation_message,
    )
    result = await _execute_continuation_mutation(
        execution=_continuation_execution_context(generation_result),
        uow=uow,
        session=session,
        request=request,
        continuation_message=continuation_message,
        existing_message=existing_message,
        payload_identity_provider=payload_identity_provider,
        command=command,
        settled_command=settled_command,
        deleted_source_message_id=deleted_source_message_id,
        durable_action=durable_action,
    )
    _verify_source_delete_replay(result, request, deleted_source_message_id)
    if durable_action is not None:
        await _terminalize_continuation_action(uow, durable_action, result, generation_result)
    if durable_action is not None or not result.evidence.replayed:
        await uow.commit()
    return result


# lint-ignore: chat-usecase-owner-scope - continuation message ID uniqueness and idempotency lookup
async def persist_continuation_message(
    *,
    uow: UnitOfWorkInterface,
    request: ContinueAssistantMessageUseCaseRequest,
    source_message: ChatMessage,
    full_content: str,
    reasoning_content: str,
    generation_request: GenerationRequestSnapshot | None,
    generation_result: GenerationResult | None,
    generation_telemetry: GenerationTelemetry | None,
    delete_source_after_continue: bool,
    durable_action: DurableActionRecord | None = None,
) -> PersistedContinuationMessageResult:
    continuation_message = build_continuation_message(
        request=request,
        source_message=source_message,
        full_content=full_content,
        reasoning_content=reasoning_content,
        generation_request=generation_request,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
        delete_source_after_continue=delete_source_after_continue,
    )
    deleted_source_message_id = request.source_message_id if delete_source_after_continue else None
    async with uow:
        result = await _persist_continuation_in_uow(
            uow=uow,
            request=request,
            continuation_message=continuation_message,
            generation_result=generation_result,
            delete_source_after_continue=delete_source_after_continue,
            durable_action=durable_action,
            deleted_source_message_id=deleted_source_message_id,
        )
    return PersistedContinuationMessageResult(
        message=result.message,
        deleted_source_message_id=deleted_source_message_id,
        session_revision=result.session_revision,
        evidence=result.evidence,
    )
