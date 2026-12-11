"""Dependency providers for provider management use cases."""

from collections.abc import Callable

import httpx2
from fastapi import Depends, Request

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.infrastructure.providers.factory import create_llm_provider_from_config
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_httpx_client,
    get_unit_of_work,
)
from filomesa.presentation.dependencies.provider_model_list_dependencies import get_provider_model_list_cache
from filomesa.usecase.provider import (
    CreateProviderUseCase,
    DeleteProviderUseCase,
    GetLlamaSwapConfigUseCase,
    GetProviderStatusUseCase,
    ListProvidersUseCase,
    ProviderDraftModelTestUseCase,
    UpdateProviderUseCase,
)


def _get_provider_registry(request: Request) -> ProviderRegistryInterface:
    """Get provider registry from app state."""
    registry = getattr(request.app.state, "provider_registry", None)
    if registry is None:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "Provider registry not initialized")
    return registry


def _provider_factory_adapter(
    request: Request,
    httpx_client: httpx2.AsyncClient,
    config: ProviderConfig,
    api_key: str | None,
) -> LLMProviderInterface:
    storage = getattr(request.app.state, "storage_service", None)
    return create_llm_provider_from_config(
        config,
        api_key=api_key,
        httpx_client=httpx_client,
        openai_http_client=request.app.state.openai_http_client,
        storage=storage,
    )


def _provider_factory_adapter_for(
    request: Request,
    httpx_client: httpx2.AsyncClient,
) -> Callable[[ProviderConfig, str | None], LLMProviderInterface]:
    def factory_adapter(config: ProviderConfig, api_key: str | None) -> LLMProviderInterface:
        return _provider_factory_adapter(request, httpx_client, config, api_key)

    return factory_adapter


async def get_create_provider_usecase(
    request: Request,
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    httpx_client: httpx2.AsyncClient = Depends(get_httpx_client),
    provider_model_list_cache: ProviderModelListCacheInterface = Depends(get_provider_model_list_cache),
) -> CreateProviderUseCase:
    """Dependency provider for CreateProviderUseCase."""

    return CreateProviderUseCase(
        uow,
        _get_provider_registry(request),
        _provider_factory_adapter_for(request, httpx_client),
        provider_model_list_cache=provider_model_list_cache,
    )


async def get_update_provider_usecase(
    request: Request,
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    httpx_client: httpx2.AsyncClient = Depends(get_httpx_client),
    provider_model_list_cache: ProviderModelListCacheInterface = Depends(get_provider_model_list_cache),
) -> UpdateProviderUseCase:
    """Dependency provider for UpdateProviderUseCase."""

    return UpdateProviderUseCase(
        uow,
        _get_provider_registry(request),
        _provider_factory_adapter_for(request, httpx_client),
        provider_model_list_cache=provider_model_list_cache,
    )


async def get_delete_provider_usecase(
    request: Request,
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    provider_model_list_cache: ProviderModelListCacheInterface = Depends(get_provider_model_list_cache),
) -> DeleteProviderUseCase:
    """Dependency provider for DeleteProviderUseCase."""
    return DeleteProviderUseCase(
        uow,
        _get_provider_registry(request),
        provider_model_list_cache=provider_model_list_cache,
    )


async def get_list_providers_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListProvidersUseCase:
    """Dependency provider for ListProvidersUseCase."""
    return ListProvidersUseCase(uow)


async def get_provider_status_usecase(request: Request) -> GetProviderStatusUseCase:
    """Dependency provider for GetProviderStatusUseCase."""
    return GetProviderStatusUseCase(_get_provider_registry(request))


async def get_llama_swap_config_usecase(
    request: Request,
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetLlamaSwapConfigUseCase:
    """Dependency provider for GetLlamaSwapConfigUseCase."""
    return GetLlamaSwapConfigUseCase(_get_provider_registry(request), uow)


async def get_test_provider_draft_model_usecase(
    request: Request,
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    httpx_client: httpx2.AsyncClient = Depends(get_httpx_client),
) -> ProviderDraftModelTestUseCase:
    """Dependency provider for the unsaved provider draft model test."""

    return ProviderDraftModelTestUseCase(uow, _provider_factory_adapter_for(request, httpx_client))
