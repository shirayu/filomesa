"""Persistence contract for the parsed LiteLLM input-limit catalog."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import TokenCount
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals


class LiteLLMCatalogCacheRecord(BaseModel):
    """Parsed catalog payload, source URL, and the time at which it was fetched.

    ``capabilities`` maps bare catalog keys to their declared capability
    signals and is empty for records parsed before capability extraction
    existed; readers treat a missing map as empty (every capability unknown).
    """

    model_config = ConfigDict(frozen=True)

    catalog: dict[str, TokenCount]
    capabilities: dict[str, LiteLLMCapabilitySignals] = Field(default_factory=dict)
    fetched_at: datetime
    fetch_url: str | None = None


@runtime_checkable
class LiteLLMCatalogCacheRepositoryInterface(Protocol):
    """Repository for the singleton parsed LiteLLM catalog cache."""

    async def get(self) -> LiteLLMCatalogCacheRecord | None:
        """Return the persisted catalog, if one exists."""
        ...  # pragma: no cover

    async def upsert(self, record: LiteLLMCatalogCacheRecord) -> LiteLLMCatalogCacheRecord:
        """Persist a successful catalog fetch."""
        ...  # pragma: no cover


__all__ = ["LiteLLMCatalogCacheRecord", "LiteLLMCatalogCacheRepositoryInterface"]
