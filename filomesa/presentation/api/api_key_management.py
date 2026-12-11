from fastapi import APIRouter, Depends, Query

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ApiKeyId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api import handle_app_exceptions
from filomesa.presentation.api.auth import (
    CurrentAuthContext,
    get_current_auth_context,
    get_current_browser_session_auth_context,
    get_current_user,
)
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_create_api_key_usecase,
    get_deactivate_api_key_usecase,
    get_get_api_key_scopes_usecase,
    get_list_api_keys_usecase,
)
from filomesa.presentation.mappers import build_api_key_info, build_api_key_info_list
from filomesa.presentation.schemas.error import (
    API_KEY_DEACTIVATE_RESPONSES,
    API_KEY_ENDPOINT_RESPONSES,
    API_KEY_LIST_RESPONSES,
    STANDARD_ERROR_RESPONSES,
)
from filomesa.presentation.schemas.requests.api_key import ApiKeyCreateRequest
from filomesa.presentation.schemas.responses.api_key import (
    ApiKeyCreateResponse,
    ApiKeyDeactivateResponse,
    ApiKeyListResponse,
    ApiKeyScopesResponse,
)
from filomesa.usecase.api_key import (
    CreateApiKeyUseCase,
    CreateApiKeyUseCaseRequest,
    DeactivateApiKeyUseCase,
    DeactivateApiKeyUseCaseRequest,
    GetApiKeyScopesUseCase,
    GetApiKeyScopesUseCaseRequest,
    ListApiKeysUseCase,
    ListApiKeysUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.AUTH, tags=[APITag.API_KEY_MANAGEMENT])
admin_router = APIRouter(prefix=APIPrefix.API, tags=[APITag.API_KEY_MANAGEMENT])


def _validate_user_id(user: User) -> None:
    """Validate that user has a valid ID."""
    if user.id is None:
        raise AppException(AuthErrorCode.TOKEN_INVALID)


@router.post(
    APIRoute.AUTH_API_KEYS,
    response_model=ApiKeyCreateResponse,
    responses=API_KEY_ENDPOINT_RESPONSES,
)
@handle_app_exceptions
async def create_api_key(
    request: ApiKeyCreateRequest,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    usecase: CreateApiKeyUseCase = Depends(get_create_api_key_usecase),
) -> ApiKeyCreateResponse:
    """Create a new API key for the current user."""
    current_user = current_auth.user
    _validate_user_id(current_user)

    if request.scope == UserRole.ADMIN and current_auth.effective_role != UserRole.ADMIN:
        raise AppException(
            error_code=AuthErrorCode.USER_INACTIVE,
            message="Insufficient privileges to create admin-scoped API key",
        )

    # user_id is guaranteed to be UserId (not None) after _validate_user_id check
    assert current_user.id is not None, "User ID must not be None after validation"
    usecase_request = CreateApiKeyUseCaseRequest(
        user_id=current_user.id,
        user_role=current_auth.effective_role,
        name=request.name,
        scope=request.scope,
        expires_at=request.expires_at,
    )

    usecase_response = await usecase.execute(usecase_request)
    api_key_info = build_api_key_info(usecase_response.api_key_entity)

    return ApiKeyCreateResponse(
        api_key=usecase_response.api_key,
        info=api_key_info,
    )


@router.get(
    APIRoute.AUTH_API_KEYS,
    response_model=ApiKeyListResponse,
    responses=API_KEY_LIST_RESPONSES,
)
@handle_app_exceptions
async def list_api_keys(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    current_auth: CurrentAuthContext = Depends(get_current_auth_context),
    usecase: ListApiKeysUseCase = Depends(get_list_api_keys_usecase),
) -> ApiKeyListResponse:
    """List all API keys for the current user."""
    current_user = current_auth.user
    _validate_user_id(current_user)

    # user_id is guaranteed to be UserId (not None) after _validate_user_id check
    assert current_user.id is not None, "User ID must not be None after validation"
    usecase_request = ListApiKeysUseCaseRequest(
        user_id=current_user.id,
        user_role=current_auth.effective_role,
        offset=offset,
        limit=limit,
    )
    usecase_response = await usecase.execute(usecase_request)

    api_key_infos = build_api_key_info_list((item.api_key, item.created_by_username) for item in usecase_response.items)

    return ApiKeyListResponse(api_keys=api_key_infos)


@admin_router.get(
    APIRoute.AUTH_API_KEYS_ALL,
    response_model=ApiKeyListResponse,
    responses=API_KEY_ENDPOINT_RESPONSES,
)
@handle_app_exceptions
async def list_all_api_keys(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    current_admin: User = Depends(AccessControl(permit={UserRole.ADMIN})),
    current_auth: CurrentAuthContext = Depends(get_current_auth_context),
    usecase: ListApiKeysUseCase = Depends(get_list_api_keys_usecase),
) -> ApiKeyListResponse:
    """List all API keys for admin users."""
    _validate_user_id(current_admin)

    usecase_request = ListApiKeysUseCaseRequest(
        user_id=None,
        user_role=current_auth.effective_role,
        offset=offset,
        limit=limit,
    )
    usecase_response = await usecase.execute(usecase_request)

    api_key_infos = build_api_key_info_list((item.api_key, item.created_by_username) for item in usecase_response.items)
    return ApiKeyListResponse(api_keys=api_key_infos)


@router.delete(
    APIRoute.AUTH_API_KEY_BY_ID,
    response_model=ApiKeyDeactivateResponse,
    responses=API_KEY_DEACTIVATE_RESPONSES,
)
@handle_app_exceptions
async def deactivate_api_key(
    api_key_id: ApiKeyId,
    current_user: User = Depends(get_current_user),
    usecase: DeactivateApiKeyUseCase = Depends(get_deactivate_api_key_usecase),
) -> ApiKeyDeactivateResponse:
    """Deactivate an API key."""
    _validate_user_id(current_user)

    # user_id is guaranteed to be UserId (not None) after _validate_user_id check
    assert current_user.id is not None, "User ID must not be None after validation"
    usecase_request = DeactivateApiKeyUseCaseRequest(
        api_key_id=api_key_id,
        user_id=current_user.id,
    )

    usecase_response = await usecase.execute(usecase_request)

    return ApiKeyDeactivateResponse(
        message=usecase_response.message,
        deactivated_key_id=usecase_response.deactivated_key_id,
    )


@router.get(
    APIRoute.AUTH_API_KEYS_SCOPES,
    response_model=ApiKeyScopesResponse,
    responses=STANDARD_ERROR_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.USER, UserRole.ADMIN}))],
)
async def get_api_key_scopes(
    usecase: GetApiKeyScopesUseCase = Depends(get_get_api_key_scopes_usecase),
) -> ApiKeyScopesResponse:
    """Get available API key scopes."""
    usecase_request = GetApiKeyScopesUseCaseRequest()
    usecase_response = await usecase.execute(usecase_request)

    return ApiKeyScopesResponse(scopes=usecase_response.scopes)
