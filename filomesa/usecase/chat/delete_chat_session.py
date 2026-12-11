"""Use case for deleting a chat session."""

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.persisted_mutation_command_execution import execute_simple_conflict_session_delete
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


class DeleteChatSessionUseCaseRequest(UseCaseRequest):
    """Request for deleting a chat session."""

    session_id: SessionId
    user_id: UserId
    expected_revision: SessionRevision
    caller_kind: PersistedMutationCallerKind = PersistedMutationCallerKind.CHAT_SESSION_DELETE_API


class DeleteChatSessionUseCaseResponse(UseCaseResponse):
    """Response for deleting a chat session."""

    success: bool
    evidence: PersistedMutationExecutionEvidence


class DeleteChatSessionUseCase(BaseUseCase[DeleteChatSessionUseCaseRequest, DeleteChatSessionUseCaseResponse]):
    """Use case for deleting a chat session.

    Handles the complete business workflow for deleting a session:
    1. Retrieves the session
    2. Validates user has access to the session
    3. Deletes the session (and its messages via cascade)
    4. Returns success status
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        storage: MediaStorageInterface,
    ):
        """Initialize with required repositories and storage."""
        self._uow = uow
        self._storage = storage

    async def execute(self, request: DeleteChatSessionUseCaseRequest) -> DeleteChatSessionUseCaseResponse:
        """Execute the delete chat session use case.

        Args:
            request: The delete chat session request

        Returns:
            The delete chat session response with success status

        Raises:
            AppException: If session not found or user doesn't have access
        """
        async with self._uow:
            session = await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
                not_found_message=f"Chat session {request.session_id} not found",
            )

            media_keys = await self._uow.media_reference_query.find_media_keys_for_session(
                request.user_id,
                request.session_id,
            )

            async def delete_session() -> bool:
                return await self._uow.chat_session_command.delete_session_for_user(
                    request.user_id,
                    request.session_id,
                    request.expected_revision,
                )

            # execute_simple_conflict_session_delete never returns with a False value: a failed
            # command() raises via classify_simple_conflict_session_revision_miss (NoReturn), so
            # reaching this point always means the session was deleted.
            result = await execute_simple_conflict_session_delete(
                PersistedMutationExecutionContext(
                    mutation_id=PersistedMutationId.DELETE_SESSION,
                    caller_kind=request.caller_kind,
                    persisted_step_kind=PersistedMutationStepKind.SESSION_DELETE,
                    evidence_source=PersistedMutationRevisionBatonSource.NONE,
                ),
                uow=self._uow,
                session=session,
                expected_revision=request.expected_revision,
                command=delete_session,
            )
            await self._uow.media_asset_cleanup.mark_unreferenced_assets(tuple(media_keys))
            await self._uow.commit()
            await cleanup_deleted_message_media(
                uow=self._uow,
                storage=self._storage,
                user_id=request.user_id,
                media_keys=media_keys,
            )

            return DeleteChatSessionUseCaseResponse(success=result.value, evidence=result.evidence)
