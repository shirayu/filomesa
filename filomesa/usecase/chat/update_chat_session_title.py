"""Use case for updating chat session title."""

from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.persisted_mutation_command_execution import execute_simple_conflict_session_update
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


class UpdateChatSessionTitleUseCaseRequest(UseCaseRequest):
    """Request for updating chat session title."""

    session_id: SessionId
    user_id: UserId
    title: str
    expected_revision: SessionRevision


class UpdateChatSessionTitleUseCaseResponse(UseCaseResponse):
    """Response for updating chat session title."""

    session: ChatSession
    evidence: PersistedMutationExecutionEvidence


class UpdateChatSessionTitleUseCase(
    BaseUseCase[UpdateChatSessionTitleUseCaseRequest, UpdateChatSessionTitleUseCaseResponse]
):
    """Use case for updating chat session title.

    Handles the business workflow for updating session title:
    1. Validates session exists and user has access
    2. Validates title is not empty
    3. Updates the title
    4. Returns updated session
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
    ):
        """Initialize with Unit of Work."""
        self._uow = uow

    async def execute(self, request: UpdateChatSessionTitleUseCaseRequest) -> UpdateChatSessionTitleUseCaseResponse:
        """Execute the update chat session title use case.

        Args:
            request: The update title request

        Returns:
            The updated session

        Raises:
            AppException: If session not found, access denied, or title is invalid
        """
        async with self._uow:
            session = await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
                not_found_message="Chat session not found",
            )
            # Create updated session with new title (validated and trimmed by Pydantic field validator)
            try:
                updated_session_data = ChatSession.model_validate(session.model_dump() | {"title": request.title})
            except ValidationError as e:
                raise AppException(ValidationErrorCode.FIELD_REQUIRED, "Title cannot be empty") from e

            async def update_session() -> ChatSession | None:
                return await self._uow.chat_session_command.update_session_for_user(
                    updated_session_data,
                    request.user_id,
                    request.expected_revision,
                )

            result = await execute_simple_conflict_session_update(
                PersistedMutationExecutionContext(
                    mutation_id=PersistedMutationId.UPDATE_TITLE,
                    caller_kind=PersistedMutationCallerKind.CHAT_SESSION_TITLE_API,
                    persisted_step_kind=PersistedMutationStepKind.TITLE_UPDATE,
                    evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION,
                ),
                uow=self._uow,
                session=session,
                expected_revision=request.expected_revision,
                command=update_session,
            )

            # Commit the transaction
            await self._uow.commit()

            return UpdateChatSessionTitleUseCaseResponse(session=result.session, evidence=result.evidence)
