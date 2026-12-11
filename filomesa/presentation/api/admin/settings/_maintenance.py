from fastapi import Depends, Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.server.maintenance_runtime import apply_maintenance_runtime_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response,
    get_admin_settings_update_lock,
)
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_update_maintenance_settings_usecase
from filomesa.presentation.schemas.requests.admin import UpdateMaintenanceSettingsRequest
from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse
from filomesa.usecase.system_config import (
    UpdateMaintenanceSettingsUseCase,
    UpdateMaintenanceSettingsUseCaseRequest,
)


async def handle_update_maintenance_settings(
    request: Request,
    body: UpdateMaintenanceSettingsRequest,
    usecase: UpdateMaintenanceSettingsUseCase = Depends(get_update_maintenance_settings_usecase),
) -> SystemSettingsResponse:
    """Update database-owned maintenance execution settings (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateMaintenanceSettingsUseCaseRequest(maintenance=body))
        try:
            settings = apply_maintenance_runtime_settings(request.app.state, response.config.maintenance)
        except Exception as exc:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "System settings were saved, but maintenance runtime settings could not be applied",
            ) from exc
        return build_system_settings_response(response.config, settings)
