"""Provider configuration command repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.identifiers import ProviderId


@runtime_checkable
class ProviderConfigCommandRepositoryInterface(Protocol):
    """Interface for provider configuration write operations."""

    async def create(self, config: ProviderConfig, api_key: str | None) -> ProviderConfig:
        """Create a new provider configuration."""
        ...  # pragma: no cover

    async def update(
        self,
        config: ProviderConfig,
        api_key: str | None,
        *,
        update_api_key: bool = False,
    ) -> ProviderConfig:
        """Update provider configuration."""
        ...  # pragma: no cover

    async def delete(self, provider_id: ProviderId) -> None:
        """Delete provider configuration by ID."""
        ...  # pragma: no cover
