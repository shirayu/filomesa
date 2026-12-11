import asyncio
import logging

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.services.llm_provider import (
    LLMProviderInterface,
    supports_litellm_catalog,
    supports_model_management,
)
from filomesa.domain.services.provider_model_list_cache import (
    ProviderModelListCacheInterface,
    ProviderModelListCacheInvalidatedError,
    ProviderModelListGeneration,
)
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId, UserId, WireModelId
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import (
    resolve_context_window_tokens,
    resolve_input_limit_tokens,
)
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.chat.model_capability_signals import (
    extract_provider_model_attributes,
    resolve_model_capability_resolution_for_model,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ListModelsUseCaseRequest(UseCaseRequest):
    user_id: UserId


class ListModelsUseCaseResponse(UseCaseResponse):
    models: list[ProviderModel]
    partial_errors: list[str] | None = None
    availability: ModelAvailability


class ListModelsUseCase(BaseUseCase[ListModelsUseCaseRequest, ListModelsUseCaseResponse]):
    """Use case for listing available models.

    Handles the complete business workflow for retrieving available models:
    1. Calls the provider boundary for raw models, using the process-level cache when wired
    2. Handles any provider-specific errors
    3. Returns the list of available models

    This UseCase provides a consistent interface for model listing across
    different presentation layers and can be extended for model filtering,
    caching, or user-specific model access control.
    """

    def __init__(
        self,
        chat_domain_service: ChatDomainService,
        provider_registry: ProviderRegistryInterface,
        unit_of_work: UnitOfWorkInterface,
        litellm_catalog: LiteLLMContextCatalogLookup | None = None,
        provider_model_list_cache: ProviderModelListCacheInterface | None = None,
    ):
        """Initialize with required services.

        `litellm_catalog` is optional so tests and callers that do not care
        about the LiteLLM fallback can omit it; when absent, the input limit
        resolves to unknown and capabilities resolve from provider-direct
        signals only.
        """
        self._chat_domain_service = chat_domain_service
        self._provider_registry = provider_registry
        self._uow = unit_of_work
        self._litellm_catalog = litellm_catalog
        self._provider_model_list_cache = provider_model_list_cache
        self._logger = logging.getLogger(__name__)

    async def execute(self, request: ListModelsUseCaseRequest) -> ListModelsUseCaseResponse:
        """Execute the list models use case.

        Args:
            request: The list models request

        Returns:
            The list models response with available models

        Raises:
            AppException: If retrieving models fails
        """
        del request
        model_selector_settings = await self._load_model_selector_settings()
        models: list[ProviderModel] = []
        errors: list[str] = []

        provider_identifiers: list[ProviderId] = self._provider_registry.list_provider_ids()
        provider_results = await asyncio.gather(
            *(
                self._get_provider_models_result(provider_id, model_selector_settings)
                for provider_id in provider_identifiers
            )
        )
        for provider_id, provider_models, error in provider_results:
            if error is not None:
                errors.append(f"{provider_id}: {error.message or error.error_code.value}")
                continue
            models.extend(provider_models)

        await self._persist_litellm_catalog_cache()

        availability = self._compute_availability(
            provider_count=len(provider_identifiers),
            error_count=len(errors),
            model_count=len(models),
        )
        return ListModelsUseCaseResponse(models=models, partial_errors=errors or None, availability=availability)

    @staticmethod
    def _compute_availability(*, provider_count: int, error_count: int, model_count: int) -> ModelAvailability:
        if provider_count == 0:
            return ModelAvailability.NO_ACTIVE_PROVIDER
        if error_count > 0:
            return ModelAvailability.PARTIAL_FAILURE
        if model_count == 0:
            return ModelAvailability.NO_MODELS
        return ModelAvailability.AVAILABLE

    async def _get_provider_models_result(
        self,
        provider_id: ProviderId,
        model_selector_settings: ModelSelectorSettings,
    ) -> tuple[ProviderId, list[ProviderModel], AppException | None]:
        """Fetch one provider independently so a slow provider cannot serialize the registry."""
        try:
            models = await self._get_provider_models(provider_id, model_selector_settings)
            return provider_id, models, None
        except AppException as exc:
            return provider_id, [], exc

    async def _load_model_selector_settings(self) -> ModelSelectorSettings:
        async with self._uow:
            config = await self._uow.system_config.get()
            if self._litellm_catalog is not None:
                persisted_catalog = await self._uow.litellm_catalog_cache.get()
                self._litellm_catalog.restore_persisted_cache(persisted_catalog)
            if config is None:
                config = SystemConfig()
            await self._uow.commit()
            return config.model_selector

    async def _persist_litellm_catalog_cache(self) -> None:
        if self._litellm_catalog is None:
            return
        candidate = self._litellm_catalog.get_persistence_candidate()
        if candidate is None:
            return
        try:
            async with self._uow:
                await self._uow.litellm_catalog_cache.upsert(candidate)
                await self._uow.commit()
            self._litellm_catalog.mark_persistence_saved(candidate)
        except Exception as exc:  # noqa: BLE001 - auxiliary persistence must not fail model listing
            self._logger.warning("Failed to persist LiteLLM catalog cache: %s", exc)

    async def _get_provider_models(
        self,
        provider_id: ProviderId,
        model_selector_settings: ModelSelectorSettings,
    ) -> list[ProviderModel]:
        while True:
            provider = self._provider_registry.get(provider_id)
            provider_name = self._provider_registry.get_provider_name(provider_id)
            provider_type = self._provider_registry.get_provider_type(provider_id)
            supports_management = supports_model_management(provider)
            catalog_eligible = supports_litellm_catalog(provider)
            try:
                provider_models, generation = await self._get_raw_provider_models(provider_id, provider)
                models = [
                    await self._qualify_model(
                        provider_id,
                        provider_name,
                        provider_type,
                        supports_management,
                        catalog_eligible,
                        model,
                        model_selector_settings,
                    )
                    for model in provider_models
                ]
                if self._provider_model_list_cache is not None and generation is not None:
                    self._provider_model_list_cache.ensure_current(provider_id, generation)
                return models
            except ProviderModelListCacheInvalidatedError:
                continue

    async def _get_raw_provider_models(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
    ) -> tuple[tuple[ProviderModel, ...], ProviderModelListGeneration | None]:
        if self._provider_model_list_cache is None:
            return tuple(await provider.get_available_models()), None
        snapshot = await self._provider_model_list_cache.get_or_fetch(provider_id, provider.get_available_models)
        return snapshot.models, snapshot.generation

    async def _resolve_litellm_max_input_tokens(
        self,
        catalog_eligible: bool,
        provider_model_id: ProviderModelId,
    ) -> object:
        if not catalog_eligible or self._litellm_catalog is None:
            return None
        return await self._litellm_catalog.get_max_input_tokens(provider_model_id)

    async def _qualify_model(
        self,
        provider_id: ProviderId,
        provider_name: str | None,
        provider_type: ProviderType | None,
        supports_model_management: bool,
        catalog_eligible: bool,
        model: ProviderModel,
        model_selector_settings: ModelSelectorSettings,
    ) -> ProviderModel:
        provider_model_id: ProviderModelId = model.id
        wire_model_id: WireModelId = ModelIdentifier.from_provider_model_id(
            provider_id, provider_model_id
        ).to_wire_value()
        attributes = extract_provider_model_attributes(model)
        context_window_tokens, context_window_source = resolve_context_window_tokens(
            wire_model_id=wire_model_id,
            provider_context_length=getattr(model, "context_length", None),
            configured_overrides=model_selector_settings.context_window_override_map(),
        )
        capability_resolution = await resolve_model_capability_resolution_for_model(
            model,
            provider_local_id=provider_model_id,
            catalog_eligible=catalog_eligible,
            litellm_catalog=self._litellm_catalog,
        )
        input_limit_tokens: object = None
        input_limit_source: object = None
        if context_window_tokens is None:
            litellm_max_input_tokens = await self._resolve_litellm_max_input_tokens(catalog_eligible, provider_model_id)
            input_limit_tokens, input_limit_source = resolve_input_limit_tokens(
                litellm_catalog_max_input_tokens=litellm_max_input_tokens,
            )
        update: dict[str, object] = {
            "id": wire_model_id,
            "model_family": attributes.model_family,
            "estimated_vram_bytes": attributes.estimated_vram_bytes,
            "file_size_bytes": attributes.file_size_bytes,
            "provider_id": provider_id,
            "provider_name": provider_name,
            "provider_type": provider_type,
            "supports_model_management": supports_model_management,
            "context_window_tokens": context_window_tokens,
            "context_window_source": context_window_source,
            "input_limit_tokens": input_limit_tokens,
            "input_limit_source": input_limit_source,
            "capabilities": capability_resolution.capabilities,
            "capability_resolution": capability_resolution,
        }
        try:
            return model.model_copy(update=update)
        except AttributeError:
            data = model.model_dump()
            data.update(update)
            return ProviderModel(**data)
