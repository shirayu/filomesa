"""Factories for provider registry test dependencies."""

from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry


def make_provider_registry() -> ProviderRegistry:
    """Build a registry with the production model-list cache implementation."""
    return ProviderRegistry(ProviderModelListCache())
