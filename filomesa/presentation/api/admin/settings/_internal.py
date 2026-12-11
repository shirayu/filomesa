"""Handler for the internal whole-system-config endpoint."""

from fastapi import Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.logging import resolve_log_level_override, setup_logging
from filomesa.infrastructure.server.chat_streaming_runtime import apply_chat_streaming_runtime_settings
from filomesa.infrastructure.server.maintenance_runtime import apply_maintenance_runtime_settings
from filomesa.infrastructure.server.media_runtime import apply_export_runtime_settings, apply_media_runtime_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response,
    get_admin_settings_update_lock,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse
from filomesa.usecase.system_config import (
    UpdateSystemConfigInput,
    UpdateSystemConfigUseCase,
    UpdateSystemConfigUseCaseRequest,
)


async def handle_update_system_config_internal(
    request: Request,
    body: UpdateSystemConfigInternalRequest,
    usecase: UpdateSystemConfigUseCase,
    catalog_client: LiteLLMContextCatalogLookup,
) -> SystemSettingsResponse:
    """Apply the whole system configuration for the ``server-config`` CLI."""
    async with get_admin_settings_update_lock(request.app.state):
        payload = UpdateSystemConfigInput(**body.model_dump())
        response = await usecase.execute(UpdateSystemConfigUseCaseRequest(payload=payload))
        setup_logging(
            log_level=resolve_log_level_override(response.config.logging.level),
            log_format=response.config.logging.format,
            force=True,
        )
        catalog_client.set_fetch_url(response.config.llm_catalog.fetch_url)
        catalog_client.set_ttl_seconds(response.config.llm_catalog.ttl_seconds)
        settings: Settings = request.app.state.settings
        if settings.media != response.config.media:
            try:
                settings = apply_media_runtime_settings(request.app.state, response.config.media)
            except Exception as exc:
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "System settings were saved, but media runtime settings could not be applied",
                ) from exc
        if settings.export != response.config.export:
            try:
                settings = apply_export_runtime_settings(request.app.state, response.config.export)
            except Exception as exc:
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "System settings were saved, but export runtime settings could not be applied",
                ) from exc
        try:
            settings = apply_maintenance_runtime_settings(request.app.state, response.config.maintenance)
        except Exception as exc:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "System settings were saved, but maintenance runtime settings could not be applied",
            ) from exc
        try:
            settings = apply_chat_streaming_runtime_settings(request.app.state, response.config.chat_streaming)
        except Exception as exc:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "System settings were saved, but chat streaming runtime settings could not be applied",
            ) from exc

        return build_system_settings_response(response.config, settings)
