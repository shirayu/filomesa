from fastapi import Depends, Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.server.chat_streaming_runtime import apply_chat_streaming_runtime_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response,
    get_admin_settings_update_lock,
)
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_update_chat_streaming_settings_usecase
from filomesa.presentation.schemas.requests.admin import UpdateChatStreamingSettingsRequest
from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse
from filomesa.usecase.system_config import (
    UpdateChatStreamingSettingsUseCase,
    UpdateChatStreamingSettingsUseCaseRequest,
)


async def handle_update_chat_streaming_settings(
    request: Request,
    body: UpdateChatStreamingSettingsRequest,
    usecase: UpdateChatStreamingSettingsUseCase = Depends(get_update_chat_streaming_settings_usecase),
) -> SystemSettingsResponse:
    """Update database-owned chat streaming settings (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateChatStreamingSettingsUseCaseRequest(chat_streaming=body))
        try:
            settings = apply_chat_streaming_runtime_settings(request.app.state, response.config.chat_streaming)
        except Exception as exc:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "System settings were saved, but chat streaming runtime settings could not be applied",
            ) from exc
        return build_system_settings_response(response.config, settings)
