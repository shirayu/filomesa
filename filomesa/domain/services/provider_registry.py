"""Provider registry domain service interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_type import ProviderType


@runtime_checkable
class ProviderRegistryInterface(Protocol):
    """Registry for managing multiple LLM providers."""

    def get(self, provider_id: ProviderId) -> LLMProviderInterface:
        """Get provider by ID."""
        ...  # pragma: no cover

    def get_any(self, provider_id: ProviderId) -> LLMProviderInterface:
        """Get provider by ID regardless of active status.

        Raises PROVIDER_NOT_FOUND only; unlike get(), inactive providers
        are returned rather than raising PROVIDER_INACTIVE. Intended for
        read-only telemetry that is meant to be independent of is_active.
        """
        ...  # pragma: no cover

    def list_provider_ids(self) -> list[ProviderId]:
        """List all registered provider IDs (active only)."""
        ...  # pragma: no cover

    async def resolve_async(self, model_identifier: ModelIdentifier) -> LLMProviderInterface:
        """Resolve provider from a ModelIdentifier, qualifying against the provider catalog."""
        ...  # pragma: no cover

    async def resolve_identifier_async(self, model_identifier: ModelIdentifier) -> ModelIdentifier:
        """Resolve and qualify a model reference asynchronously."""
        ...  # pragma: no cover

    def get_provider_name(self, provider_id: ProviderId) -> str | None:
        """Return the display name for a provider, or None if unknown."""
        ...  # pragma: no cover

    def get_provider_type(self, provider_id: ProviderId) -> ProviderType | None:
        """Return the configured implementation type for a provider, or None if unknown."""
        ...  # pragma: no cover

    def register(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        """Register a provider in the runtime registry."""
        ...  # pragma: no cover

    def unregister(self, provider_id: ProviderId) -> None:
        """Unregister a provider from the runtime registry."""
        ...  # pragma: no cover

    def set_active(self, provider_id: ProviderId, is_active: bool) -> None:
        """Set a provider's active status."""
        ...  # pragma: no cover

    def update(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        *,
        name: str | None = None,
        provider_type: ProviderType | None = None,
        is_active: bool = True,
    ) -> None:
        """Update a provider instance and its runtime metadata."""
        ...  # pragma: no cover


__all__ = ["ProviderRegistryInterface"]
