"""Browser auth session management endpoints."""

from fastapi import APIRouter, Depends, Response

from filomesa.domain.value_objects.identifiers import AuthSessionId
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.api import handle_app_exceptions
from filomesa.presentation.api.auth import CurrentAuthContext, get_current_browser_session_auth_context
from filomesa.presentation.api.session_auth import delete_auth_cookies
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_list_auth_sessions_usecase,
    get_logout_all_usecase,
    get_revoke_auth_session_usecase,
)
from filomesa.presentation.schemas.error import AUTHENTICATED_ENDPOINT_RESPONSES, ErrorResponse
from filomesa.presentation.schemas.responses.auth import AuthSessionsResponse, LogoutResponse
from filomesa.usecase.auth import (
    ListAuthSessionsUseCase,
    ListAuthSessionsUseCaseRequest,
    LogoutAllUseCase,
    LogoutAllUseCaseRequest,
    RevokeAuthSessionUseCase,
    RevokeAuthSessionUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.AUTH, tags=[APITag.AUTHENTICATION])


@router.get(
    APIRoute.AUTH_SESSIONS,
    response_model=AuthSessionsResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
@handle_app_exceptions
async def list_sessions(
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    list_auth_sessions_usecase: ListAuthSessionsUseCase = Depends(get_list_auth_sessions_usecase),
) -> AuthSessionsResponse:
    """List active browser sessions belonging to the authenticated user."""
    user_id = current_auth.user.id
    assert user_id is not None
    assert current_auth.auth_session_id is not None
    result = await list_auth_sessions_usecase.execute(
        ListAuthSessionsUseCaseRequest(
            user_id=user_id,
            current_auth_session_id=current_auth.auth_session_id,
        )
    )
    return AuthSessionsResponse.model_validate(result.model_dump())


@router.delete(
    APIRoute.AUTH_SESSION_BY_ID,
    status_code=204,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
)
@handle_app_exceptions
async def revoke_session(
    auth_session_id: AuthSessionId,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    revoke_auth_session_usecase: RevokeAuthSessionUseCase = Depends(get_revoke_auth_session_usecase),
) -> None:
    """Revoke one non-current browser session owned by the authenticated user."""
    user_id = current_auth.user.id
    assert user_id is not None
    assert current_auth.auth_session_id is not None
    await revoke_auth_session_usecase.execute(
        RevokeAuthSessionUseCaseRequest(
            user_id=user_id,
            auth_session_id=auth_session_id,
            current_auth_session_id=current_auth.auth_session_id,
        )
    )


@router.delete(
    APIRoute.AUTH_LOGOUT_ALL,
    response_model=LogoutResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
@handle_app_exceptions
async def logout_all(
    response: Response,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    logout_all_usecase: LogoutAllUseCase = Depends(get_logout_all_usecase),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    """Revoke all browser sessions for the authenticated user and clear cookies."""
    user_id = current_auth.user.id
    assert user_id is not None
    result = await logout_all_usecase.execute(LogoutAllUseCaseRequest(user_id=user_id))
    delete_auth_cookies(response, settings=settings)
    return LogoutResponse(
        message="Successfully logged out from all sessions",
        remaining_active_session_count=result.remaining_active_session_count,
    )
