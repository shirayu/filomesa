from fastapi import Depends

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_provider_registry,
    get_settings,
    get_unit_of_work,
)
from filomesa.usecase.user_setting_get import GetUserSettingUseCase
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase


async def get_get_user_setting_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    settings: Settings = Depends(get_settings),
) -> GetUserSettingUseCase:
    """Dependency provider for GetUserSettingUseCase."""
    return GetUserSettingUseCase(
        uow,
        settings.media,
        settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds,
    )


async def get_update_user_setting_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    settings: Settings = Depends(get_settings),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
) -> UpdateUserSettingUseCase:
    """Dependency provider for UpdateUserSettingUseCase."""
    return UpdateUserSettingUseCase(
        uow,
        settings.media,
        settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds,
        provider_registry,
    )
