from fastapi import Depends, Query, status

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_create_user_usecase,
    get_delete_user_usecase,
    get_get_user_usecase,
    get_list_users_usecase,
    get_update_user_usecase,
)
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import (
    ADMIN_CREATE_USER_RESPONSES,
    ADMIN_ENDPOINT_RESPONSES,
    ADMIN_USER_MUTATION_RESPONSES,
    ADMIN_USER_PASSWORD_MUTATION_RESPONSES,
)
from filomesa.presentation.schemas.requests.admin import (
    CreateUserRequest,
    ResetUserPasswordRequest,
    UpdateUserRequest,
)
from filomesa.presentation.schemas.responses.admin import AdminUserResponse, UsersResponse
from filomesa.usecase.user import (
    CreateUserUseCase,
    CreateUserUseCaseRequest,
    DeleteUserUseCase,
    DeleteUserUseCaseRequest,
    GetUserUseCase,
    GetUserUseCaseRequest,
    ListUsersUseCase,
    ListUsersUseCaseRequest,
    UpdateUserUseCase,
    UpdateUserUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=f"{APIPrefix.API}/admin", tags=[APITag.ADMIN])


def _convert_to_user_response(user: User) -> AdminUserResponse:
    """Convert User entity to AdminUserResponse for presentation."""
    return AdminUserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        expires_at=user.expires_at,
    )


@router.get(
    APIRoute.ADMIN_USERS,
    response_model=UsersResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def list_users(
    page: int = Query(ge=0),
    limit: int = Query(ge=1, le=UserSettings.MAX_USERS_PER_PAGE),
    usecase: ListUsersUseCase = Depends(get_list_users_usecase),
) -> UsersResponse:
    """List all users (admin only)."""
    request = ListUsersUseCaseRequest(page=page, limit=limit)
    result = await usecase.execute(request)

    user_responses = [_convert_to_user_response(user) for user in result.users]

    return UsersResponse(
        users=user_responses,
        total=result.total,
        page=result.page,
        limit=result.limit,
        total_pages=result.total_pages,
    )


@router.post(
    APIRoute.ADMIN_USERS,
    response_model=AdminUserResponse,
    status_code=status.HTTP_201_CREATED,
    responses=ADMIN_CREATE_USER_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def create_user(
    request: CreateUserRequest,
    usecase: CreateUserUseCase = Depends(get_create_user_usecase),
) -> AdminUserResponse:
    """Create a new user (admin only)."""
    usecase_request = CreateUserUseCaseRequest(
        username=request.username,
        email=request.email,
        password=request.password.get_secret_value(),
        role=request.role,
        expires_at=request.expires_at,
    )
    result = await usecase.execute(usecase_request)

    return _convert_to_user_response(result.user)


@router.get(
    APIRoute.ADMIN_USER_BY_ID,
    response_model=AdminUserResponse,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_user(
    user_id: UserId,
    usecase: GetUserUseCase = Depends(get_get_user_usecase),
) -> AdminUserResponse:
    """Get user by ID (admin only)."""
    request = GetUserUseCaseRequest(user_id=user_id)
    result = await usecase.execute(request)

    return _convert_to_user_response(result.user)


@router.put(
    APIRoute.ADMIN_USER_BY_ID,
    response_model=AdminUserResponse,
    responses=ADMIN_USER_MUTATION_RESPONSES,
)
async def update_user(
    user_id: UserId,
    request: UpdateUserRequest,
    current_user: User = Depends(AccessControl(permit={UserRole.ADMIN})),
    usecase: UpdateUserUseCase = Depends(get_update_user_usecase),
) -> AdminUserResponse:
    """Update user (admin only)."""
    usecase_request = UpdateUserUseCaseRequest(
        user_id=user_id,
        actor_user_id=current_user.id,
        username=request.username,
        email=request.email,
        role=request.role,
        is_active=request.is_active,
        expires_at=request.expires_at,
        expires_at_provided="expires_at" in request.model_fields_set,
    )
    result = await usecase.execute(usecase_request)

    return _convert_to_user_response(result.user)


@router.put(
    APIRoute.ADMIN_USER_PASSWORD,
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ADMIN_USER_PASSWORD_MUTATION_RESPONSES,
)
async def reset_user_password(
    user_id: UserId,
    request: ResetUserPasswordRequest,
    current_user: User = Depends(AccessControl(permit={UserRole.ADMIN})),
    usecase: UpdateUserUseCase = Depends(get_update_user_usecase),
) -> None:
    """Reset an admin-managed user's password and invalidate all sessions."""
    await usecase.execute(
        UpdateUserUseCaseRequest(
            user_id=user_id,
            actor_user_id=current_user.id,
            password=request.password.get_secret_value(),
        )
    )


@router.runtime_endpoint(
    RuntimeEndpointId.ADMIN_USER_DELETE,
    status_code=status.HTTP_204_NO_CONTENT,
    responses=ADMIN_USER_MUTATION_RESPONSES,
)
async def delete_user(
    user_id: UserId,
    current_user: User = Depends(AccessControl(permit={UserRole.ADMIN})),
    usecase: DeleteUserUseCase = Depends(get_delete_user_usecase),
) -> None:
    """Delete user (admin only)."""
    request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=current_user.id)
    await usecase.execute(request)
