"""Authenticated user self-service endpoints."""

from fastapi import APIRouter, Depends, status

from filomesa.presentation.api.auth import (
    CurrentAuthContext,
    get_current_auth_context,
    get_current_browser_session_auth_context,
)
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_change_password_usecase,
    get_update_profile_usecase,
)
from filomesa.presentation.schemas.error import (
    STANDARD_ERROR_RESPONSES,
    USER_PASSWORD_MUTATION_RESPONSES,
    USER_PROFILE_MUTATION_RESPONSES,
)
from filomesa.presentation.schemas.requests.user_self_service import ChangePasswordRequest, UpdateMeRequest
from filomesa.presentation.schemas.responses.auth import UserResponse
from filomesa.usecase.user import (
    ChangePasswordUseCase,
    ChangePasswordUseCaseRequest,
    UpdateProfileUseCase,
    UpdateProfileUseCaseRequest,
)

router = APIRouter(prefix=f"{APIPrefix.API}/users", tags=[APITag.AUTHENTICATION])


@router.get(
    APIRoute.USER_ME,
    response_model=UserResponse,
    responses=STANDARD_ERROR_RESPONSES,
)
async def get_me(current_auth: CurrentAuthContext = Depends(get_current_auth_context)) -> UserResponse:
    """Get current user information."""
    current_user = current_auth.user
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role,
        is_active=current_user.is_active,
        session_expires_at=current_auth.session_expires_at,
    )


@router.put(
    APIRoute.USER_ME,
    response_model=UserResponse,
    responses=USER_PROFILE_MUTATION_RESPONSES,
)
async def update_me(
    request: UpdateMeRequest,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    usecase: UpdateProfileUseCase = Depends(get_update_profile_usecase),
) -> UserResponse:
    """Update the authenticated user's profile."""
    assert current_auth.user.id is not None
    result = await usecase.execute(
        UpdateProfileUseCaseRequest(
            user_id=current_auth.user.id,
            username=request.username,
            email=request.email,
        )
    )
    user = result.user
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        session_expires_at=current_auth.session_expires_at,
    )


@router.put(
    APIRoute.USER_ME_PASSWORD,
    status_code=status.HTTP_204_NO_CONTENT,
    responses=USER_PASSWORD_MUTATION_RESPONSES,
)
async def change_password(
    request: ChangePasswordRequest,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    usecase: ChangePasswordUseCase = Depends(get_change_password_usecase),
) -> None:
    """Change the authenticated user's password and invalidate all sessions."""
    assert current_auth.user.id is not None
    await usecase.execute(
        ChangePasswordUseCaseRequest(
            user_id=current_auth.user.id,
            current_password=request.current_password.get_secret_value(),
            new_password=request.new_password.get_secret_value(),
        )
    )
