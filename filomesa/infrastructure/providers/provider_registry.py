"""Provider registry implementation."""

from typing import TypeGuard

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.provider_model_list_cache import (
    ProviderModelListCacheInterface,
    ProviderModelListCacheInvalidatedError,
)
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_type import ProviderType


class _RegisteredProvider(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    provider: LLMProviderInterface
    is_active: bool
    name: str | None = None
    provider_type: ProviderType | None = None


class ProviderRegistry(ProviderRegistryInterface):
    """In-memory registry for LLM providers."""

    def __init__(self, provider_model_list_cache: ProviderModelListCacheInterface) -> None:
        self._providers: dict[ProviderId, _RegisteredProvider] = {}
        self._provider_model_list_cache = provider_model_list_cache

    def get_provider_name(self, provider_id: ProviderId) -> str | None:
        registered = self._providers.get(provider_id)
        return registered.name if registered is not None else None

    def get_provider_type(self, provider_id: ProviderId) -> ProviderType | None:
        registered = self._providers.get(provider_id)
        return registered.provider_type if registered is not None else None

    def register(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        self._providers[provider_id] = _RegisteredProvider(
            provider=provider,
            is_active=is_active,
            name=name,
            provider_type=provider_type,
        )

    def unregister(self, provider_id: ProviderId) -> None:
        self._providers.pop(provider_id, None)

    def set_active(self, provider_id: ProviderId, is_active: bool) -> None:
        registered = self._providers.get(provider_id)
        if registered is None:
            raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, f"Provider '{provider_id}' not found")
        self._providers[provider_id] = _RegisteredProvider(
            provider=registered.provider,
            is_active=is_active,
            name=registered.name,
            provider_type=registered.provider_type,
        )

    def update(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        """Update an existing provider with a new instance.

        Used when provider configuration changes (e.g., api_key, base_url).
        """
        existing = self._providers.get(provider_id)
        self._providers[provider_id] = _RegisteredProvider(
            provider=provider,
            is_active=is_active,
            name=name if name is not None else existing.name if existing else None,
            provider_type=provider_type if provider_type is not None else existing.provider_type if existing else None,
        )

    def get(self, provider_id: ProviderId) -> LLMProviderInterface:
        registered = self._providers.get(provider_id)
        if registered is None:
            raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, f"Provider '{provider_id}' not found")
        if not registered.is_active:
            raise AppException(ProviderErrorCode.PROVIDER_INACTIVE, f"Provider '{provider_id}' is inactive")
        return registered.provider

    def get_any(self, provider_id: ProviderId) -> LLMProviderInterface:
        registered = self._providers.get(provider_id)
        if registered is None:
            raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, f"Provider '{provider_id}' not found")
        return registered.provider

    def list_provider_ids(self) -> list[ProviderId]:
        return [provider_id for provider_id, registered in self._providers.items() if registered.is_active]

    async def resolve_async(self, model_identifier: ModelIdentifier) -> LLMProviderInterface:
        identifier = await self.resolve_identifier_async(model_identifier)
        provider = self.get(identifier.provider_id)
        return provider

    async def resolve_identifier_async(self, model_identifier: ModelIdentifier) -> ModelIdentifier:
        provider_id = self._resolve_provider_id(model_identifier)
        await self._ensure_model_exists(provider_id, model_identifier.provider_model_id)
        return ModelIdentifier.from_provider_model_id(provider_id, model_identifier.provider_model_id)

    def _resolve_provider_id(self, model_identifier: ModelIdentifier) -> ProviderId:
        if not model_identifier.is_default_provider():
            return model_identifier.provider_id
        active_provider_ids: list[ProviderId] = self.list_provider_ids()
        if not active_provider_ids:
            raise AppException(ProviderErrorCode.NO_ACTIVE_PROVIDER, "No active provider configured")
        if len(active_provider_ids) > 1:
            raise AppException(
                ProviderErrorCode.AMBIGUOUS_MODEL_REFERENCE,
                "An unqualified model reference requires a single active provider",
            )
        return active_provider_ids[0]

    async def _ensure_model_exists(
        self,
        provider_id: ProviderId,
        provider_model_id: ProviderModelId,
    ) -> None:
        while True:
            provider = self.get(provider_id)
            try:
                snapshot = await self._provider_model_list_cache.get_or_fetch(
                    provider_id, provider.get_available_models
                )
            except ProviderModelListCacheInvalidatedError:
                continue
            model_ids = _model_ids_from_catalog(list(snapshot.models))
            if provider_model_id not in model_ids:
                raise AppException(ProviderErrorCode.MODEL_NOT_FOUND, f"Model '{provider_model_id}' not found")
            return


def _model_ids_from_catalog(catalog: object) -> frozenset[str]:
    """Extract model IDs from a provider catalog without narrowing casts."""
    if not _is_object_list(catalog):
        return frozenset()
    provider_model_ids: set[ProviderModelId] = set()
    for model in catalog:
        model_object: object = model
        model_id = getattr(model_object, "id", None)
        if model_id is not None:
            provider_model_ids.add(str(model_id))
    return frozenset(provider_model_ids)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    """Narrow a provider catalog container without assuming its item model type."""
    return isinstance(value, list)
