from fastapi import APIRouter, Depends, Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.server.media_runtime import apply_media_runtime_settings
from filomesa.presentation.api.admin.settings._chat_streaming import handle_update_chat_streaming_settings
from filomesa.presentation.api.admin.settings._internal import handle_update_system_config_internal
from filomesa.presentation.api.admin.settings._maintenance import handle_update_maintenance_settings
from filomesa.presentation.api.admin.settings._response_builders import (
    build_system_settings_response,
    get_admin_settings_update_lock,
)
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.admin_usecase_dependencies import (
    get_get_llm_catalog_status_usecase,
    get_get_system_config_usecase,
    get_refresh_llm_catalog_usecase,
    get_update_chat_streaming_settings_usecase,
    get_update_llm_catalog_settings_usecase,
    get_update_llm_provider_settings_usecase,
    get_update_maintenance_settings_usecase,
    get_update_media_cleanup_policy_usecase,
    get_update_media_settings_usecase,
    get_update_model_selector_settings_usecase,
    get_update_system_config_usecase,
)
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_litellm_context_catalog_client,
    get_settings,
)
from filomesa.presentation.schemas.error import ADMIN_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.admin import (
    UpdateChatStreamingSettingsRequest,
    UpdateLlmCatalogSettingsRequest,
    UpdateLlmProviderSettingsRequest,
    UpdateMaintenanceSettingsRequest,
    UpdateMediaCleanupPolicyRequest,
    UpdateMediaSettingsRequest,
    UpdateModelSelectorSettingsRequest,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.presentation.schemas.responses.admin import (
    LiteLLMCatalogRefreshResponse,
    LiteLLMCatalogStatusResponse,
    SystemSettingsResponse,
)
from filomesa.usecase.system_config import (
    GetLlmCatalogStatusUseCase,
    GetLlmCatalogStatusUseCaseRequest,
    GetSystemConfigUseCase,
    GetSystemConfigUseCaseRequest,
    LlmProviderApiKeyUpdate,
    RefreshLlmCatalogUseCase,
    RefreshLlmCatalogUseCaseRequest,
    UpdateChatStreamingSettingsUseCase,
    UpdateLlmCatalogSettingsUseCase,
    UpdateLlmCatalogSettingsUseCaseRequest,
    UpdateLlmProviderSettingsUseCase,
    UpdateLlmProviderSettingsUseCaseRequest,
    UpdateMaintenanceSettingsUseCase,
    UpdateMediaCleanupPolicyUseCase,
    UpdateMediaCleanupPolicyUseCaseRequest,
    UpdateMediaSettingsUseCase,
    UpdateMediaSettingsUseCaseRequest,
    UpdateModelSelectorSettingsUseCase,
    UpdateModelSelectorSettingsUseCaseRequest,
    UpdateSystemConfigUseCase,
)

router = APIRouter(prefix=f"{APIPrefix.API}/admin", tags=[APITag.ADMIN])


@router.put(
    APIRoute.ADMIN_SETTINGS_MAINTENANCE,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_maintenance_settings(
    request: Request,
    body: UpdateMaintenanceSettingsRequest,
    usecase: UpdateMaintenanceSettingsUseCase = Depends(get_update_maintenance_settings_usecase),
) -> SystemSettingsResponse:
    return await handle_update_maintenance_settings(request, body, usecase)


@router.put(
    APIRoute.ADMIN_SETTINGS_CHAT_STREAMING,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_chat_streaming_settings(
    request: Request,
    body: UpdateChatStreamingSettingsRequest,
    usecase: UpdateChatStreamingSettingsUseCase = Depends(get_update_chat_streaming_settings_usecase),
) -> SystemSettingsResponse:
    return await handle_update_chat_streaming_settings(request, body, usecase)


@router.get(
    APIRoute.ADMIN_SETTINGS,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_system_settings(
    settings: Settings = Depends(get_settings),
    usecase: GetSystemConfigUseCase = Depends(get_get_system_config_usecase),
) -> SystemSettingsResponse:
    """Get system settings (admin only)."""
    response = await usecase.execute(GetSystemConfigUseCaseRequest())

    return build_system_settings_response(response.config, settings)


@router.put(
    APIRoute.ADMIN_SETTINGS_LLM_PROVIDER,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_llm_provider_settings(
    request: Request,
    body: UpdateLlmProviderSettingsRequest,
    settings: Settings = Depends(get_settings),
    usecase: UpdateLlmProviderSettingsUseCase = Depends(get_update_llm_provider_settings_usecase),
) -> SystemSettingsResponse:
    """Update LLM provider settings (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(
            UpdateLlmProviderSettingsUseCaseRequest(
                provider_type=body.provider_type,
                base_url=body.base_url,
                api_key=LlmProviderApiKeyUpdate(
                    mode=body.api_key.mode,
                    value=body.api_key.value.get_secret_value() if body.api_key.value else None,
                ),
                timeout_seconds=body.timeout_seconds,
                model_management_url=body.model_management_url,
            )
        )
        return build_system_settings_response(response.config, settings)


@router.put(
    APIRoute.ADMIN_SETTINGS_MEDIA,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_media_settings(
    request: Request,
    body: UpdateMediaSettingsRequest,
    usecase: UpdateMediaSettingsUseCase = Depends(get_update_media_settings_usecase),
) -> SystemSettingsResponse:
    """Update media settings (admin only). Applies immediately."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateMediaSettingsUseCaseRequest(media=body))
        settings: Settings = request.app.state.settings
        if settings.media != response.config.media:
            try:
                settings = apply_media_runtime_settings(request.app.state, response.config.media)
            except Exception as exc:
                raise AppException(
                    ServerErrorCode.INTERNAL_ERROR,
                    "System settings were saved, but media runtime settings could not be applied",
                ) from exc

        return build_system_settings_response(response.config, settings)


@router.put(
    APIRoute.ADMIN_SETTINGS_MEDIA_CLEANUP,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_media_cleanup_policy(
    request: Request,
    body: UpdateMediaCleanupPolicyRequest,
    usecase: UpdateMediaCleanupPolicyUseCase = Depends(get_update_media_cleanup_policy_usecase),
) -> SystemSettingsResponse:
    """Update the administrator media cleanup policy (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateMediaCleanupPolicyUseCaseRequest(media_cleanup_policy=body))
        return build_system_settings_response(response.config, request.app.state.settings)


@router.put(
    APIRoute.ADMIN_SETTINGS_MODEL_SELECTOR,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_model_selector_settings(
    request: Request,
    body: UpdateModelSelectorSettingsRequest,
    settings: Settings = Depends(get_settings),
    usecase: UpdateModelSelectorSettingsUseCase = Depends(get_update_model_selector_settings_usecase),
) -> SystemSettingsResponse:
    """Update model selector settings (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateModelSelectorSettingsUseCaseRequest(model_selector=body))
        return build_system_settings_response(response.config, settings)


@router.put(
    APIRoute.ADMIN_SETTINGS_LLM_CATALOG,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_llm_catalog_settings(
    request: Request,
    body: UpdateLlmCatalogSettingsRequest,
    settings: Settings = Depends(get_settings),
    usecase: UpdateLlmCatalogSettingsUseCase = Depends(get_update_llm_catalog_settings_usecase),
    catalog_client: LiteLLMContextCatalogLookup = Depends(get_litellm_context_catalog_client),
) -> SystemSettingsResponse:
    """Update LiteLLM catalog settings (admin only)."""
    async with get_admin_settings_update_lock(request.app.state):
        response = await usecase.execute(UpdateLlmCatalogSettingsUseCaseRequest(llm_catalog=body))
        catalog_client.set_fetch_url(response.config.llm_catalog.fetch_url)
        catalog_client.set_ttl_seconds(response.config.llm_catalog.ttl_seconds)
        return build_system_settings_response(response.config, settings)


@router.get(
    APIRoute.ADMIN_SETTINGS_LLM_CATALOG_STATUS,
    response_model=LiteLLMCatalogStatusResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_llm_catalog_status(
    usecase: GetLlmCatalogStatusUseCase = Depends(get_get_llm_catalog_status_usecase),
) -> LiteLLMCatalogStatusResponse:
    """Get the persisted LiteLLM catalog cache status (admin only)."""
    response = await usecase.execute(GetLlmCatalogStatusUseCaseRequest())
    return LiteLLMCatalogStatusResponse(
        fetched_at=response.fetched_at,
        fetch_url=response.fetch_url,
        model_count=response.model_count,
    )


@router.post(
    APIRoute.ADMIN_SETTINGS_LLM_CATALOG_REFRESH,
    response_model=LiteLLMCatalogRefreshResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def refresh_llm_catalog(
    usecase: RefreshLlmCatalogUseCase = Depends(get_refresh_llm_catalog_usecase),
) -> LiteLLMCatalogRefreshResponse:
    """Force an immediate LiteLLM catalog fetch (admin only)."""
    response = await usecase.execute(RefreshLlmCatalogUseCaseRequest())
    return LiteLLMCatalogRefreshResponse(refreshed=response.refreshed, model_count=response.model_count)


@router.put(
    APIRoute.ADMIN_SETTINGS_INTERNAL,
    response_model=SystemSettingsResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
    include_in_schema=False,
)
async def update_system_config_internal(
    request: Request,
    body: UpdateSystemConfigInternalRequest,
    usecase: UpdateSystemConfigUseCase = Depends(get_update_system_config_usecase),
    catalog_client: LiteLLMContextCatalogLookup = Depends(get_litellm_context_catalog_client),
) -> SystemSettingsResponse:
    """Whole-config update for the `server-config` CLI only."""
    return await handle_update_system_config_internal(request, body, usecase, catalog_client)
