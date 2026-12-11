"""Persistence helpers for sending chat messages."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.continuation_persistence import build_persisted_parts_and_telemetry
from filomesa.usecase.chat.durable_action_settlement import terminalize_claimed_action
from filomesa.usecase.common.chat import (
    get_existing_message_by_id,
    get_existing_message_in_session,
    get_session_for_user,
)
from filomesa.usecase.common.chat_message_identity import ensure_same_persisted_message_payload
from filomesa.usecase.common.decision_series import ensure_decision_series_after, ensure_normal_chat_generation_allowed
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedAssistantMessageResult,
    PersistedMutationExecutionContext,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import execute_retry_noop_message_mutation


async def persist_user_message_if_not_exists(
    *,
    uow: UnitOfWorkInterface,
    user_message: ChatMessage,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
    expected_revision: SessionRevision,
) -> PersistedMutationExecutionEvidence:
    async with uow:
        session = await get_session_for_user(uow.chat_session_query, session_id, user_id)
        existing_message = await get_existing_message_by_id(uow, user_message, session_id)
        await ensure_normal_chat_generation_allowed(uow, session_id, [user_message])

        def ensure_payload_identity(existing: ChatMessage, candidate: ChatMessage) -> ChatMessage:
            return ensure_same_persisted_message_payload(
                existing,
                candidate,
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                mismatch_message="message_id is already used for a different user message.",
            )

        async def persist_message() -> ChatMessage:
            return await uow.chat_message_command.add_session_message(session_id, user_message)

        result = await execute_retry_noop_message_mutation(
            PersistedMutationExecutionContext(
                mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
                caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
                persisted_step_kind=PersistedMutationStepKind.USER_MESSAGE_PERSIST,
                evidence_source=PersistedMutationRevisionBatonSource.EXISTING_SESSION_RETRY,
            ),
            uow=uow,
            session=session,
            expected_revision=expected_revision,
            existing_message=existing_message,
            candidate_message=user_message,
            message_id=message_id,
            payload_identity_provider=ensure_payload_identity,
            command=persist_message,
        )
        if not result.evidence.replayed:
            await uow.commit()
        return result.evidence


def _assistant_execution_context(
    generation_result: GenerationResult | None,
    *,
    stream_kind: PersistedMutationStreamKind,
) -> PersistedMutationExecutionContext:
    if generation_result is not None and generation_result.finish_reason == FinishReason.ABORTED:
        return PersistedMutationExecutionContext(
            mutation_id=PersistedMutationId.ABORT_PARTIAL,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_ABORT_ACTION,
            persisted_step_kind=PersistedMutationStepKind.ABORT_SEND_PARTIAL_PERSIST,
            evidence_source=PersistedMutationRevisionBatonSource.HISTORY_RECOVERY,
            stream_kind=stream_kind,
        )
    return PersistedMutationExecutionContext(
        mutation_id=PersistedMutationId.SEND_ASSISTANT_MESSAGE,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
        persisted_step_kind=PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST,
        evidence_source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
    )


async def persist_assistant_message(  # lint-ignore: chat-usecase-owner-scope - message ID uniqueness
    *,
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    user_id: UserId,
    message_id: MessageId,
    parent_message_id: MessageId,
    full_content: str,
    reasoning_content: str,
    generation_request: GenerationRequestSnapshot | None,
    generation_result: GenerationResult | None,
    generation_telemetry: GenerationTelemetry | None,
    expected_revision: SessionRevision,
    durable_action: DurableActionRecord | None = None,
) -> PersistedAssistantMessageResult:
    assistant_parts, normalized_telemetry = build_persisted_parts_and_telemetry(
        full_content=full_content,
        reasoning_content=reasoning_content,
        generation_telemetry=generation_telemetry,
    )
    assistant_message = ChatMessage(
        id=message_id,
        role=MessageRole.ASSISTANT,
        parts=assistant_parts,
        generation_request=generation_request,
        generation_result=generation_result,
        generation_telemetry=normalized_telemetry,
        session_id=session_id,
        user_id=user_id,
        parent_chat_message_id=parent_message_id,
        created_at=datetime.now(UTC),
    )

    async with uow:
        session = await get_session_for_user(uow.chat_session_query, session_id, user_id)
        existing_message = await get_existing_message_in_session(uow, message_id, session_id)
        await ensure_decision_series_after(uow, session_id, [assistant_message])

        def ensure_payload_identity(existing: ChatMessage, candidate: ChatMessage) -> ChatMessage:
            return ensure_same_persisted_message_payload(
                existing,
                candidate,
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                mismatch_message="assistant_message_id is already used in this session.",
            )

        async def persist_message() -> ChatMessage:
            return await uow.chat_message_command.add_session_message(session_id, assistant_message)

        result = await execute_retry_noop_message_mutation(
            _assistant_execution_context(
                generation_result,
                stream_kind=PersistedMutationStreamKind.SEND,
            ),
            uow=uow,
            session=session,
            expected_revision=expected_revision,
            existing_message=existing_message,
            candidate_message=assistant_message,
            message_id=message_id,
            payload_identity_provider=ensure_payload_identity,
            command=persist_message,
            durable_action_id=durable_action.action_id if durable_action is not None else None,
        )
        if durable_action is not None:
            await terminalize_claimed_action(
                uow=uow,
                action=durable_action,
                revision=result.session_revision,
                selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
                selected_message_id=result.message.id,
                result={
                    "status": "persisted",
                    "partial": generation_result is not None
                    and generation_result.finish_reason == FinishReason.ABORTED,
                },
            )
        if durable_action is not None or not result.evidence.replayed:
            await uow.commit()
    return PersistedAssistantMessageResult(
        message=result.message,
        session_revision=result.session_revision,
        evidence=result.evidence,
    )
