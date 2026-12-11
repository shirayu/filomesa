"""Use case for deleting a batch of chat messages as one atomic graph mutation."""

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


class DeleteChatMessagesUseCaseRequest(UseCaseRequest):
    """Request for deleting the canonical sibling branch selected by one target."""

    session_id: SessionId
    target_message_id: MessageId
    user_id: UserId
    expected_revision: SessionRevision


class DeleteChatMessagesUseCaseResponse(UseCaseResponse):
    """Response for deleting a batch of chat messages."""

    deleted_message_ids: list[MessageId]
    deleted_descendant_count: int
    session_revision: SessionRevision
    evidence: PersistedMutationExecutionEvidence


class DeleteChatMessagesUseCase(BaseUseCase[DeleteChatMessagesUseCaseRequest, DeleteChatMessagesUseCaseResponse]):
    """Use case for deleting multiple messages and their descendants as one graph command.

    Unlike calling the single-message delete endpoint once per message, this use case owns the
    whole graph mutation and its conditional revision bump in a single transaction: either every
    requested message (and its descendants) is removed and the revision moves forward exactly
    once, or nothing is removed and the caller gets a conflict/not-found error to reconcile from.
    """

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface | None = None):
        """Initialize with unit of work."""
        self._uow = uow
        self._storage = storage

    @staticmethod
    def _execution_context() -> PersistedMutationExecutionContext:
        """Build the only policy context valid for the branch-delete entrypoint."""
        return PersistedMutationExecutionContext(
            mutation_id=PersistedMutationId.BRANCH_DELETE,
            caller_kind=PersistedMutationCallerKind.CHAT_BRANCH_DELETE_API,
            persisted_step_kind=PersistedMutationStepKind.BRANCH_DELETE,
            evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION,
        )

    async def execute(self, request: DeleteChatMessagesUseCaseRequest) -> DeleteChatMessagesUseCaseResponse:
        """Execute the batch delete chat messages use case.

        Args:
            request: The batch delete message request

        Returns:
            The delete response with deletion statistics

        Raises:
            AppException(SESSION_NOT_FOUND): Session does not exist or is not owned by the user
            AppException(MESSAGE_NOT_FOUND): A requested message does not exist in the session
            AppException(MESSAGE_DELETE_FAILED): Deletion failed
        """
        async with self._uow:
            session = await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
            )

            target = await self._uow.chat_message_by_id_query.get_message_in_session(
                request.session_id,
                request.target_message_id,
            )
            if target is None:
                raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND)

            siblings = await self._uow.chat_message_by_id_query.list_sibling_message_ids_in_session(
                request.session_id,
                target.parent_chat_message_id,
            )
            canonical_roots = tuple(siblings)
            if request.target_message_id not in canonical_roots:
                raise AppException(ChatErrorCode.MESSAGE_DELETE_FAILED)

            result = await execute_settled_graph_delete(
                self._execution_context(),
                uow=self._uow,
                session=session,
                expected_revision=request.expected_revision,
                root_message_ids=canonical_roots,
            )

            await self._uow.media_asset_cleanup.mark_unreferenced_assets(result.value.media_keys)

            await self._uow.commit()
            await cleanup_deleted_message_media(
                uow=self._uow,
                storage=self._storage,
                user_id=request.user_id,
                media_keys=result.value.media_keys,
            )

            return DeleteChatMessagesUseCaseResponse(
                deleted_message_ids=list(result.value.root_message_ids),
                deleted_descendant_count=len(result.value.descendant_message_ids),
                session_revision=result.evidence.session_revision,
                evidence=result.evidence,
            )
