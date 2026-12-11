"""Stop/finalize endpoint for an in-flight persisted assistant stream."""

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.durable_action_contract import (
    StopActionRequest,
    StopActionResult,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.usecase_dependencies import get_stop_persisted_stream_usecase
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.usecase.chat.stop_persisted_stream import (
    StopPersistedStreamUseCase,
    StopPersistedStreamUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.runtime_endpoint(
    RuntimeEndpointId.STREAM_STOP,
    response_model=StopActionResult,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def stop_persisted_stream(
    session_id: SessionId,
    message_id: MessageId,
    request: StopActionRequest,
    current_user: User = Depends(get_current_user),
    usecase: StopPersistedStreamUseCase = Depends(get_stop_persisted_stream_usecase),
):
    """Stop an in-flight persisted stream and wait for its partial content to commit.

    Only returns after the aborted assistant message has committed (or the use case has
    determined there was nothing to persist); the frontend must not treat the stream as
    stopped before this responds. See docs/frontend/architecture/chat/streaming.md.
    """
    assert current_user.id is not None
    usecase_request = StopPersistedStreamUseCaseRequest(
        session_id=session_id,
        assistant_message_id=message_id,
        user_id=current_user.id,
        action_id=request.action_id,
    )
    result = await usecase.execute(usecase_request)
    return result.result
