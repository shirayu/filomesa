"""Domain-facing contracts for the LiteLLM input-limit catalog."""

from typing import Protocol, runtime_checkable

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals


@runtime_checkable
class LiteLLMContextCatalogLookup(Protocol):
    """Lookup surface a use case needs from the LiteLLM catalog infrastructure.

    Fetch, TTL caching, and parsing are infrastructure concerns owned by
    `infrastructure/providers/litellm_context_catalog.py`; use cases only
    depend on this narrow read contract.
    """

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        """Return the cached LiteLLM `max_input_tokens` for a bare provider-local key, or None."""
        ...  # pragma: no cover

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        """Return the cached LiteLLM capability signals for a bare provider-local key, or None."""
        ...  # pragma: no cover

    def set_fetch_url(self, fetch_url: str) -> None:
        """Update the fetch URL and invalidate the cache so the next lookup refetches from it."""
        ...  # pragma: no cover

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        """Update the cache TTL used for both freshness checks and persisted-cache restoration."""
        ...  # pragma: no cover

    def restore_persisted_cache(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        """Restore a still-fresh persisted cache record into process memory."""
        ...  # pragma: no cover

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        """Return the last successful fetch that has not been persisted yet."""
        ...  # pragma: no cover

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        """Mark a persistence candidate as committed."""
        ...  # pragma: no cover


class LiteLLMContextCatalogAdmin(LiteLLMContextCatalogLookup, Protocol):
    """Administrative refresh surface for the catalog owner."""

    async def refresh(self) -> LiteLLMCatalogCacheRecord | None:
        """Force a fetch and return its parsed record, or None on failure."""
        ...  # pragma: no cover


__all__ = ["LiteLLMContextCatalogAdmin", "LiteLLMContextCatalogLookup"]
