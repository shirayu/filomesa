"""Build and execute low-level continuation message persistence commands."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import SessionRevision
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.continuation_persistence import build_persisted_parts_and_telemetry
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.settled_graph_delete import stage_settled_graph_delete
from filomesa.usecase.common.chat_message_identity import (
    build_source_delete_replay_snapshot,
    ensure_same_persisted_message_payload,
)


def build_continuation_message(
    *,
    request: ContinueAssistantMessageUseCaseRequest,
    source_message: ChatMessage,
    full_content: str,
    reasoning_content: str,
    generation_request: GenerationRequestSnapshot | None,
    generation_result: GenerationResult | None,
    generation_telemetry: GenerationTelemetry | None,
    delete_source_after_continue: bool,
) -> ChatMessage:
    parts, normalized_telemetry = build_persisted_parts_and_telemetry(
        full_content=full_content,
        reasoning_content=reasoning_content,
        generation_telemetry=generation_telemetry,
    )
    replay_snapshot = None
    if delete_source_after_continue:
        replay_snapshot = build_source_delete_replay_snapshot(
            source_message=source_message,
            continuation_parts=parts,
            continuation_parent_chat_message_id=source_message.parent_chat_message_id,
            continuation_generation_request=generation_request,
            continuation_generation_result=generation_result,
            continuation_generation_telemetry=normalized_telemetry,
            edited_content=request.edited_content,
        )
    return ChatMessage(
        id=request.assistant_message_id,
        role=MessageRole.ASSISTANT,
        parts=parts,
        generation_request=generation_request,
        generation_result=generation_result,
        generation_telemetry=normalized_telemetry,
        continuation_source_message_id=source_message.id if not delete_source_after_continue else None,
        deleted_source_message_id=source_message.id if delete_source_after_continue else None,
        deleted_source_replay_snapshot=replay_snapshot,
        session_id=request.session_id,
        user_id=request.user_id,
        parent_chat_message_id=source_message.parent_chat_message_id,
        created_at=datetime.now(UTC),
    )


def ensure_continuation_payload_identity(
    existing: ChatMessage,
    candidate: ChatMessage,
    *,
    request: ContinueAssistantMessageUseCaseRequest,
) -> ChatMessage:
    return ensure_same_persisted_message_payload(
        existing,
        candidate,
        session_id=request.session_id,
        user_id=request.user_id,
        message_id=request.assistant_message_id,
        mismatch_message="assistant_message_id is already used in this session.",
    )


async def persist_continuation_command(
    *,
    uow: UnitOfWorkInterface,
    request: ContinueAssistantMessageUseCaseRequest,
    continuation_message: ChatMessage,
    delete_source_after_continue: bool,
) -> ChatMessage:
    persisted_message = await uow.chat_message_command.add_session_message(
        request.session_id,
        continuation_message,
    )
    if delete_source_after_continue:
        deleted = await uow.chat_message_command.remove_session_message(
            request.session_id,
            request.source_message_id,
        )
        if not deleted:
            raise AppException(
                ChatErrorCode.MESSAGE_DELETE_FAILED,
                "Failed to delete continuation source message",
            )
    return persisted_message


async def persist_settled_replacement(
    next_revision: SessionRevision,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    request: ContinueAssistantMessageUseCaseRequest,
    continuation_message: ChatMessage,
) -> ChatMessage:
    persisted_message = await uow.chat_message_command.add_session_message(
        request.session_id,
        continuation_message,
    )
    await stage_settled_graph_delete(
        uow=uow,
        session=session,
        expected_revision=request.expected_revision,
        next_revision=next_revision,
        root_message_ids=(request.source_message_id,),
        explicit_successor_message_id=request.assistant_message_id,
    )
    return persisted_message
