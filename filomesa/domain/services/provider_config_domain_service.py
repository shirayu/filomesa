from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.repositories.provider_config_command import ProviderConfigCommandRepositoryInterface
from filomesa.domain.repositories.provider_config_query import ProviderConfigQueryRepositoryInterface
from filomesa.domain.value_objects.identifiers import ProviderId


class ProviderConfigDomainService:
    def __init__(
        self,
        provider_config_query: ProviderConfigQueryRepositoryInterface,
        provider_config_command: ProviderConfigCommandRepositoryInterface,
    ) -> None:
        self._query = provider_config_query
        self._command = provider_config_command

    async def get_by_id(self, provider_id: ProviderId) -> ProviderConfig | None:
        return await self._query.get_by_id(provider_id)

    async def list_all(self) -> list[ProviderConfig]:
        return await self._query.list_all()

    async def list_active(self) -> list[ProviderConfig]:
        return await self._query.list_active()

    async def get_api_key(self, provider_id: ProviderId) -> str | None:
        return await self._query.get_api_key(provider_id)

    async def create(
        self,
        config: ProviderConfig,
        api_key: str | None,
    ) -> ProviderConfig:
        return await self._command.create(config, api_key)

    async def update(
        self,
        config: ProviderConfig,
        api_key: str | None,
        *,
        update_api_key: bool = False,
    ) -> ProviderConfig:
        return await self._command.update(
            config,
            api_key,
            update_api_key=update_api_key,
        )

    async def delete(self, provider_id: ProviderId) -> None:
        await self._command.delete(provider_id)
