"""User setting API endpoints."""

from fastapi import APIRouter, Depends

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_get_user_setting_usecase,
    get_update_user_setting_usecase,
)
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.user_setting import (
    UpdateAttachmentsSettingRequest,
    UpdateChatSettingRequest,
    UpdateDisplaySettingRequest,
    UpdateMediaCleanupSettingRequest,
    UpdateModelRuntimeSettingRequest,
    UpdateNotificationsSettingRequest,
)
from filomesa.presentation.schemas.responses.user_setting import UserSettingResponse, UserSettingsResponseGroups
from filomesa.presentation.schemas.responses.user_setting_export import (
    UserSettingExportResponse,
    user_setting_export_response_from_setting,
)
from filomesa.usecase.user_setting_common import UserSettingSnapshotResponse
from filomesa.usecase.user_setting_get import (
    GetUserSettingUseCase,
    GetUserSettingUseCaseRequest,
)
from filomesa.usecase.user_setting_update import (
    UpdateAttachmentsSettingUseCaseRequest,
    UpdateChatSettingUseCaseRequest,
    UpdateDisplaySettingUseCaseRequest,
    UpdateMediaCleanupSettingUseCaseRequest,
    UpdateModelRuntimeSettingUseCaseRequest,
    UpdateNotificationsSettingUseCaseRequest,
    UpdateUserSettingUseCase,
)

router = APIRouter(prefix=f"{APIPrefix.API}/users/me", tags=[APITag.AUTHENTICATION])


@router.get(
    APIRoute.USER_SETTINGS,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def get_user_settings(
    current_user: User = Depends(get_current_user),
    usecase: GetUserSettingUseCase = Depends(get_get_user_setting_usecase),
) -> UserSettingResponse:
    """Get current user's settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = GetUserSettingUseCaseRequest(user_id=current_user.id)
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.get(
    APIRoute.USER_SETTINGS_EXPORT,
    response_model=UserSettingExportResponse,
    responses={401: {"model": ErrorResponse}},
)
async def export_user_settings(
    current_user: User = Depends(get_current_user),
    usecase: GetUserSettingUseCase = Depends(get_get_user_setting_usecase),
) -> UserSettingExportResponse:
    """Get a portable export envelope of the current user's editable settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = GetUserSettingUseCaseRequest(user_id=current_user.id)
    response = await usecase.execute(request)

    return user_setting_export_response_from_setting(response.setting)


@router.put(
    APIRoute.USER_SETTINGS_DISPLAY,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_display_settings(
    update_request: UpdateDisplaySettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update current user's display settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateDisplaySettingUseCaseRequest(user_id=current_user.id, **update_request.get_set_fields())
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.put(
    APIRoute.USER_SETTINGS_CHAT,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_chat_settings(
    update_request: UpdateChatSettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update current user's chat settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateChatSettingUseCaseRequest(user_id=current_user.id, **update_request.get_set_fields())
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.put(
    APIRoute.USER_SETTINGS_ATTACHMENTS,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_attachments_settings(
    update_request: UpdateAttachmentsSettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update current user's attachment settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateAttachmentsSettingUseCaseRequest(user_id=current_user.id, **update_request.get_set_fields())
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.put(
    APIRoute.USER_SETTINGS_NOTIFICATIONS,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_notifications_settings(
    update_request: UpdateNotificationsSettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update current user's notification settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateNotificationsSettingUseCaseRequest(user_id=current_user.id, **update_request.get_set_fields())
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.put(
    APIRoute.USER_SETTINGS_MODEL_RUNTIME,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_model_runtime_settings(
    update_request: UpdateModelRuntimeSettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update current user's model runtime settings."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateModelRuntimeSettingUseCaseRequest(user_id=current_user.id, **update_request.get_set_fields())
    response = await usecase.execute(request)

    return user_setting_response_from_usecase(response)


@router.put(
    APIRoute.USER_SETTINGS_MEDIA_CLEANUP,
    response_model=UserSettingResponse,
    responses={401: {"model": ErrorResponse}},
)
async def update_media_cleanup_settings(
    update_request: UpdateMediaCleanupSettingRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update the current user's media cleanup setting."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)

    request = UpdateMediaCleanupSettingUseCaseRequest(
        user_id=current_user.id,
        **update_request.get_set_fields(),
    )
    response = await usecase.execute(request)
    return user_setting_response_from_usecase(response)


def user_setting_response_from_usecase(
    response: UserSettingSnapshotResponse,
) -> UserSettingResponse:
    """Build the public full-snapshot setting response from a use case result."""
    return UserSettingResponse(
        settings=UserSettingsResponseGroups(
            display=response.setting.display,
            chat=response.setting.chat,
            attachments=response.setting.attachments,
            notifications=response.setting.notifications,
            media_cleanup=response.setting.media_cleanup,
            model_runtime=response.setting.model_runtime,
        ),
        model_preferences=response.setting.model_preferences,
        model_label_definitions=response.setting.model_label_definitions,
        model_label_group_definitions=response.setting.model_label_group_definitions,
        media_cleanup_policy_admin=response.media_cleanup_policy_admin,
        media_cleanup_policy_effective=response.media_cleanup_policy_effective,
        media_cleanup_policy_allowed_modes=response.media_cleanup_policy_allowed_modes,
        client_image_resize_policy=response.client_image_resize_policy,
        client_image_resize_effective=response.client_image_resize_effective,
        client_image_resize_max_side_px=response.client_image_resize_max_side_px,
        client_image_resize_max_bytes=response.client_image_resize_max_bytes,
        client_image_resize_avif_quality_ratio=response.client_image_resize_avif_quality_ratio,
        message_text_max_bytes=response.message_text_max_bytes,
        temporary_attachment_retention_hours=response.temporary_attachment_retention_hours,
    )
