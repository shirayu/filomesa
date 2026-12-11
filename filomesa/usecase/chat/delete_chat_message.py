"""Use case for deleting a chat message."""

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision, UserId
from filomesa.usecase.chat.settled_graph_delete import execute_settled_graph_delete
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.media.delete_after_message_cleanup import cleanup_deleted_message_media


class DeleteChatMessageUseCaseRequest(UseCaseRequest):
    """Request for deleting a chat message."""

    session_id: SessionId
    message_id: MessageId
    user_id: UserId
    expected_revision: SessionRevision


class DeleteChatMessageUseCaseResponse(UseCaseResponse):
    """Response for deleting a chat message."""

    deleted_message_id: MessageId
    deleted_descendant_count: int
    session_revision: SessionRevision
    evidence: PersistedMutationExecutionEvidence


class DeleteChatMessageUseCase(BaseUseCase[DeleteChatMessageUseCaseRequest, DeleteChatMessageUseCaseResponse]):
    """Use case for deleting a chat message and its descendants.

    Handles the complete business workflow for deleting a message:
    1. Validates user has access to the session
    2. Validates message exists and belongs to the session
    3. Counts descendants before deletion (to avoid race conditions)
    4. Deletes the message and all descendants via cascade deletion
    5. Returns deletion statistics

    This UseCase follows the DDD Aggregate Pattern - all message deletions
    are performed through the ChatSession aggregate root.
    """

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface):
        """Initialize with unit of work and media storage."""
        self._uow = uow
        self._storage = storage

    async def execute(self, request: DeleteChatMessageUseCaseRequest) -> DeleteChatMessageUseCaseResponse:
        """Execute the delete chat message use case.

        Args:
            request: The delete message request

        Returns:
            The delete message response with deletion statistics

        Raises:
            AppException(SESSION_NOT_FOUND): Session does not exist or is not owned by the user
            AppException(MESSAGE_NOT_FOUND): Message does not exist
            AppException(MESSAGE_DELETE_FAILED): Deletion failed
        """
        async with self._uow:
            # 1. Validate session exists and user has access
            session = await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
            )
            # 2. Verify message exists and belongs to the session
            message = await self._uow.chat_message_by_id_query.get_message_in_session(
                request.session_id,
                request.message_id,
            )
            if message is None:
                raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND)

            # 3. Claim, settle, and delete through the shared graph boundary.
            result = await execute_settled_graph_delete(
                PersistedMutationExecutionContext(
                    mutation_id=PersistedMutationId.DELETE_MESSAGE,
                    caller_kind=PersistedMutationCallerKind.CHAT_MESSAGE_DELETE_API,
                    persisted_step_kind=PersistedMutationStepKind.MESSAGE_DELETE,
                    evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION,
                ),
                uow=self._uow,
                session=session,
                expected_revision=request.expected_revision,
                root_message_ids=(request.message_id,),
            )

            await self._uow.media_asset_cleanup.mark_unreferenced_assets(result.value.media_keys)

            # 5. Commit the transaction
            await self._uow.commit()
            await cleanup_deleted_message_media(
                uow=self._uow,
                storage=self._storage,
                user_id=request.user_id,
                media_keys=result.value.media_keys,
            )

            return DeleteChatMessageUseCaseResponse(
                deleted_message_id=request.message_id,
                deleted_descendant_count=len(result.value.descendant_message_ids),
                session_revision=result.evidence.session_revision,
                evidence=result.evidence,
            )
