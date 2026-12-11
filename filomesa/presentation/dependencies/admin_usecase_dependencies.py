"""Dependency providers for admin-related use cases."""

from fastapi import Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogAdmin
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.release_source import ReleaseSource
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_github_release_source,
    get_litellm_context_catalog_client,
    get_settings,
    get_unit_of_work,
)
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.release_update import CheckReleaseUpdateUseCase
from filomesa.usecase.system_config import (
    GetLlmCatalogStatusUseCase,
    GetSystemConfigUseCase,
    RefreshLlmCatalogUseCase,
    UpdateChatStreamingSettingsUseCase,
    UpdateExportLimitSettingsUseCase,
    UpdateLlmCatalogSettingsUseCase,
    UpdateLlmProviderSettingsUseCase,
    UpdateMaintenanceSettingsUseCase,
    UpdateMediaCleanupPolicyUseCase,
    UpdateMediaSettingsUseCase,
    UpdateModelSelectorSettingsUseCase,
    UpdateSystemConfigUseCase,
)


async def get_check_release_update_usecase(
    release_source: ReleaseSource = Depends(get_github_release_source),
) -> CheckReleaseUpdateUseCase:
    """Dependency provider for the administrator release update check."""
    return CheckReleaseUpdateUseCase(release_source)


async def get_get_system_config_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetSystemConfigUseCase:
    """Dependency provider for GetSystemConfigUseCase."""
    return GetSystemConfigUseCase(uow)


async def get_update_llm_provider_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateLlmProviderSettingsUseCase:
    """Dependency provider for UpdateLlmProviderSettingsUseCase."""
    return UpdateLlmProviderSettingsUseCase(uow)


async def get_update_media_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateMediaSettingsUseCase:
    """Dependency provider for UpdateMediaSettingsUseCase."""
    return UpdateMediaSettingsUseCase(uow)


async def get_update_export_limit_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateExportLimitSettingsUseCase:
    """Dependency provider for UpdateExportLimitSettingsUseCase."""
    return UpdateExportLimitSettingsUseCase(uow)


async def get_update_maintenance_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateMaintenanceSettingsUseCase:
    """Dependency provider for UpdateMaintenanceSettingsUseCase."""
    return UpdateMaintenanceSettingsUseCase(uow)


async def get_update_chat_streaming_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateChatStreamingSettingsUseCase:
    """Dependency provider for UpdateChatStreamingSettingsUseCase."""
    return UpdateChatStreamingSettingsUseCase(uow)


async def get_update_media_cleanup_policy_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateMediaCleanupPolicyUseCase:
    """Dependency provider for UpdateMediaCleanupPolicyUseCase."""
    return UpdateMediaCleanupPolicyUseCase(uow)


async def get_update_model_selector_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateModelSelectorSettingsUseCase:
    """Dependency provider for UpdateModelSelectorSettingsUseCase."""
    return UpdateModelSelectorSettingsUseCase(uow)


async def get_update_llm_catalog_settings_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateLlmCatalogSettingsUseCase:
    """Dependency provider for UpdateLlmCatalogSettingsUseCase."""
    return UpdateLlmCatalogSettingsUseCase(uow)


async def get_update_system_config_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateSystemConfigUseCase:
    """Dependency provider for UpdateSystemConfigUseCase (internal CLI-only endpoint)."""
    return UpdateSystemConfigUseCase(uow)


async def get_get_llm_catalog_status_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetLlmCatalogStatusUseCase:
    """Dependency provider for GetLlmCatalogStatusUseCase."""
    return GetLlmCatalogStatusUseCase(uow)


async def get_refresh_llm_catalog_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    catalog: LiteLLMContextCatalogAdmin = Depends(get_litellm_context_catalog_client),
) -> RefreshLlmCatalogUseCase:
    """Dependency provider for the administrator-triggered catalog refresh."""
    return RefreshLlmCatalogUseCase(uow, catalog)


async def get_admin_media_usecase(
    request: Request,  # noqa: ARG001 - required for dependency overrides in tests
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    settings: Settings = Depends(get_settings),
) -> AdminMediaUseCase:
    """Dependency provider for AdminMediaUseCase."""
    return AdminMediaUseCase(
        uow=uow,
        storage=storage,
        claim_retry_seconds=settings.maintenance_execution.cleanup_orphaned_media.claim_retry_seconds,
    )
