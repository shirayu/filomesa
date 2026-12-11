"""Stub repositories for provider configuration tests."""

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.repositories.provider_config_command import ProviderConfigCommandRepositoryInterface
from filomesa.domain.repositories.provider_config_query import ProviderConfigQueryRepositoryInterface
from filomesa.domain.value_objects.identifiers import ProviderId


class StubProviderConfigQueryRepository(ProviderConfigQueryRepositoryInterface):
    """In-memory provider config query repository."""

    def __init__(self) -> None:
        self._configs: dict[ProviderId, ProviderConfig] = {}

    async def get_by_id(self, provider_id: ProviderId) -> ProviderConfig | None:
        return self._configs.get(provider_id)

    async def list_all(self) -> list[ProviderConfig]:
        return list(self._configs.values())

    async def list_active(self) -> list[ProviderConfig]:
        return [config for config in self._configs.values() if config.is_active]

    async def get_api_key(self, provider_id: ProviderId) -> str | None:
        return None

    def _store(self, config: ProviderConfig) -> None:
        self._configs[config.id] = config


class StubProviderConfigCommandRepository(ProviderConfigCommandRepositoryInterface):
    """In-memory provider config command repository."""

    def __init__(self, query_repo: StubProviderConfigQueryRepository) -> None:
        self._query_repo = query_repo

    async def create(self, config: ProviderConfig, api_key: str | None) -> ProviderConfig:
        self._query_repo._store(config)
        return config

    async def update(
        self,
        config: ProviderConfig,
        api_key: str | None,
        *,
        update_api_key: bool = False,
    ) -> ProviderConfig:
        if await self._query_repo.get_by_id(config.id) is None:
            raise ValueError(f"Provider config not found: {config.id}")
        self._query_repo._store(config)
        return config

    async def delete(self, provider_id: ProviderId) -> None:
        if await self._query_repo.get_by_id(provider_id) is None:
            raise ValueError(f"Provider config not found: {provider_id}")
        self._query_repo._configs.pop(provider_id, None)
