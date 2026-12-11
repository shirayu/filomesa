from fastapi import Depends, Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ExportLimitSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.server.media_runtime import apply_export_runtime_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response,
    get_admin_settings_update_lock,
)
from filomesa.presentation.api.admin.settings._router import router
from filomesa.presentation.constants import APIRoute
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_update_export_limit_settings_usecase
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.schemas.error import ADMIN_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.admin import UpdateExportLimitSettingsRequest
from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse
from filomesa.usecase.system_config import (
    UpdateExportLimitSettingsUseCase,
    UpdateExportLimitSettingsUseCaseRequest,
)


@router.put(
    APIRoute.ADMIN_SETTINGS_EXPORT,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_export_limit_settings(
    request: Request,
    body: UpdateExportLimitSettingsRequest,
    usecase: UpdateExportLimitSettingsUseCase = Depends(get_update_export_limit_settings_usecase),
) -> SystemSettingsResponse:
    """Update chat export and import limits (admin only). Applies immediately."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(
            UpdateExportLimitSettingsUseCaseRequest(export=ExportLimitSettings.model_validate(body.model_dump()))
        )
        settings: Settings = request.app.state.settings
        if settings.export != response.config.export:
            try:
                settings = apply_export_runtime_settings(request.app.state, response.config.export)
            except Exception as exc:
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "System settings were saved, but export runtime settings could not be applied",
                ) from exc

        return build_system_settings_response(response.config, settings)
