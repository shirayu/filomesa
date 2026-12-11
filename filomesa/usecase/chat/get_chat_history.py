"""Use case for exporting portable chat session documents."""

from datetime import UTC, datetime

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import (
    UnitOfWorkInterface,
)
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.runtime_history_contract import RuntimeHistoryUnsettled
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionCursor
from filomesa.usecase.chat.get_runtime_history import GetRuntimeHistoryRequest, load_runtime_history_snapshot
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry


class GetChatHistoryUseCaseRequest(UseCaseRequest):
    """Request for getting chat history."""

    session_id: SessionId
    user_id: UserId
    offset: int = 0
    limit: int | None = PaginationSettings.DEFAULT_LIMIT
    order: str = "asc"
    active_message_id: MessageId | None = None
    """When set, restricts the exported messages to the root-to-leaf path ending at
    this message, instead of the full tree. Applied before offset/limit pagination."""


class GetChatHistoryUseCaseResponse(UseCaseResponse):
    """Portable document data for chat session export."""

    exported_at: datetime
    session: ChatSession
    messages: list[ChatMessage]
    total_count: int
    workflow_execution_entries: list[WorkflowExecutionLogEntry]
    workflow_execution_next_cursor: WorkflowExecutionCursor | None
    media_part_metadata: MediaPartMetadataMap


def _select_active_path_messages(messages: list[ChatMessage], active_message_id: MessageId) -> list[ChatMessage]:
    """Restrict messages to the root-to-leaf path ending at active_message_id.

    Mirrors the frontend's selectActivePathMessages (tree/selectors/traversal.ts)
    so server-rendered TOML exports match the active-path scope the client applies
    to JSON exports.
    """
    messages_by_identity = {message.id: message for message in messages if message.id is not None}
    child_message_identities = {
        message.parent_chat_message_id for message in messages if message.parent_chat_message_id is not None
    }

    active_message = messages_by_identity.get(active_message_id)
    if active_message is None:
        raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Active export path message was not found")
    if active_message_id in child_message_identities:
        raise AppException(ChatErrorCode.INVALID_PARENT_RELATIONSHIP, "Active export path message is not a leaf")

    path_identities = _collect_active_path_identities(messages_by_identity, active_message)
    return [message for message in messages if message.id in path_identities]


def _collect_active_path_identities(
    messages_by_identity: dict[MessageId, ChatMessage], active_message: ChatMessage
) -> set[MessageId]:
    path_identities: set[MessageId] = set()
    visited_identities: set[MessageId] = set()
    current = active_message
    while True:
        current_identity = current.id
        if current_identity is None:
            raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Active export path message has no ID")
        if current_identity in visited_identities:
            raise AppException(ChatErrorCode.CIRCULAR_REFERENCE_DETECTED, "Cyclic parent chain in export")
        visited_identities.add(current_identity)
        path_identities.add(current_identity)

        parent_identity = current.parent_chat_message_id
        if parent_identity is None:
            break
        current = messages_by_identity.get(parent_identity)
        if current is None:
            raise AppException(ChatErrorCode.INVALID_PARENT_RELATIONSHIP, "Broken parent chain in export")
    return path_identities


class GetChatHistoryUseCase(BaseUseCase[GetChatHistoryUseCaseRequest, GetChatHistoryUseCaseResponse]):
    """Use case for getting chat history.

    Handles the complete business workflow for getting chat history:
    1. Retrieves the session
    2. Validates user has access to the session
    3. Retrieves messages in flat format
    4. Returns the session and messages
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
    ):
        """Initialize with required repositories."""
        self._uow = uow

    async def execute(self, request: GetChatHistoryUseCaseRequest) -> GetChatHistoryUseCaseResponse:
        """Execute the get chat history use case.

        Args:
            request: The get chat history request

        Returns:
            The get chat history response with session and messages

        Raises:
            AppException: If session not found or user doesn't have access
        """
        async with self._uow:
            runtime_history = await load_runtime_history_snapshot(
                self._uow,
                GetRuntimeHistoryRequest(
                    session_id=request.session_id,
                    user_id=request.user_id,
                ),
            )
            if isinstance(runtime_history, RuntimeHistoryUnsettled):
                raise AppException(ChatErrorCode.CANONICAL_HISTORY_REQUIRED, "canonical-history-required")

            session = await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
                not_found_message=f"Chat session {request.session_id} not found",
            )

            messages = list(runtime_history.messages)
            if request.active_message_id is not None:
                messages = _select_active_path_messages(messages, request.active_message_id)
            total_count = len(messages)
            if request.order == "desc":
                messages.reverse()
            if request.limit is None:
                messages = messages[request.offset :]
            else:
                messages = messages[request.offset : request.offset + request.limit]
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, messages)
            workflow_execution_entries = [
                WorkflowExecutionLogEntry(
                    execution_record=item.execution,
                    step_records=list(item.steps),
                )
                for item in runtime_history.workflow_history
            ]

            return GetChatHistoryUseCaseResponse(
                exported_at=datetime.now(UTC),
                session=session,
                messages=messages,
                total_count=total_count,
                workflow_execution_entries=workflow_execution_entries,
                workflow_execution_next_cursor=None,
                media_part_metadata=media_part_metadata,
            )
