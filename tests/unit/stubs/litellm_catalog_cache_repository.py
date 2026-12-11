"""In-memory LiteLLM catalog cache repository stub."""

from filomesa.domain.repositories.litellm_catalog_cache_repository import (
    LiteLLMCatalogCacheRecord,
    LiteLLMCatalogCacheRepositoryInterface,
)


class StubLiteLLMCatalogCacheRepository(LiteLLMCatalogCacheRepositoryInterface):
    """Store one parsed catalog record in memory."""

    def __init__(self) -> None:
        self._record: LiteLLMCatalogCacheRecord | None = None

    async def get(self) -> LiteLLMCatalogCacheRecord | None:
        return self._record

    async def upsert(self, record: LiteLLMCatalogCacheRecord) -> LiteLLMCatalogCacheRecord:
        self._record = record
        return record
