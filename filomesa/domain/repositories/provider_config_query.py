"""Provider configuration query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.identifiers import ProviderId


@runtime_checkable
class ProviderConfigQueryRepositoryInterface(Protocol):
    """Interface for provider configuration read-only operations."""

    async def get_by_id(self, provider_id: ProviderId) -> ProviderConfig | None:
        """Get provider configuration by ID."""
        ...  # pragma: no cover

    async def list_all(self) -> list[ProviderConfig]:
        """List all provider configurations."""
        ...  # pragma: no cover

    async def list_active(self) -> list[ProviderConfig]:
        """List all active provider configurations."""
        ...  # pragma: no cover

    async def get_api_key(self, provider_id: ProviderId) -> str | None:
        """Get the API key for a provider."""
        ...  # pragma: no cover
