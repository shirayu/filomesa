"""Delete chat message endpoints (single message and batch/branch delete)."""

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_delete_chat_message_usecase,
    get_delete_chat_messages_usecase,
)
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.chat import DeleteChatBranchRequest
from filomesa.presentation.schemas.responses.chat import (
    DeleteChatBranchResponse,
    DeleteChatMessageResponse,
)
from filomesa.usecase.chat.delete_chat_message import (
    DeleteChatMessageUseCase,
    DeleteChatMessageUseCaseRequest,
)
from filomesa.usecase.chat.delete_chat_messages import (
    DeleteChatMessagesUseCase,
    DeleteChatMessagesUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.runtime_endpoint(
    RuntimeEndpointId.MESSAGE_DELETE,
    response_model=DeleteChatMessageResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def delete_chat_message(
    session_id: SessionId,
    message_id: MessageId,
    expected_revision: SessionRevision,
    current_user: User = Depends(get_current_user),
    usecase: DeleteChatMessageUseCase = Depends(get_delete_chat_message_usecase),
):
    """Delete a chat message and all its descendants."""
    assert current_user.id is not None

    request = DeleteChatMessageUseCaseRequest(
        session_id=session_id,
        message_id=message_id,
        user_id=current_user.id,
        expected_revision=expected_revision,
    )
    result = await usecase.execute(request)

    return DeleteChatMessageResponse(
        deleted_message_id=result.deleted_message_id,
        deleted_descendant_count=result.deleted_descendant_count,
        session_revision=result.session_revision,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.BRANCH_DELETE,
    response_model=DeleteChatBranchResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def delete_chat_branch(
    session_id: SessionId,
    request: DeleteChatBranchRequest,
    current_user: User = Depends(get_current_user),
    usecase: DeleteChatMessagesUseCase = Depends(get_delete_chat_messages_usecase),
):
    """Delete the target's canonical sibling set and all descendants.

    Owns the whole graph mutation and its conditional revision bump in one transaction: either
    every requested message is removed and the revision moves forward exactly once, or nothing
    is removed and the caller gets a conflict/not-found error to reconcile from.
    """
    assert current_user.id is not None

    usecase_request = DeleteChatMessagesUseCaseRequest(
        session_id=session_id,
        target_message_id=request.target_message_id,
        user_id=current_user.id,
        expected_revision=request.expected_revision,
    )
    result = await usecase.execute(usecase_request)

    return DeleteChatBranchResponse(
        deleted_message_ids=result.deleted_message_ids,
        deleted_descendant_count=result.deleted_descendant_count,
        session_revision=result.session_revision,
    )
