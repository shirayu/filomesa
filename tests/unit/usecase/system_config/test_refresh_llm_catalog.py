"""Tests for administrator-triggered LiteLLM catalog refresh."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.litellm_catalog_cache_repository import (
    LiteLLMCatalogCacheRecord,
    LiteLLMCatalogCacheRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals
from filomesa.usecase.system_config.refresh_llm_catalog import (
    RefreshLlmCatalogUseCase,
    RefreshLlmCatalogUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class StubCatalogAdmin:
    def __init__(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        self.record = record
        self.saved: LiteLLMCatalogCacheRecord | None = None

    async def refresh(self) -> LiteLLMCatalogCacheRecord | None:
        return self.record

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        return self.record.catalog.get(provider_local_id) if self.record is not None else None

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        return self.record.capabilities.get(provider_local_id) if self.record is not None else None

    def set_fetch_url(self, fetch_url: str) -> None:
        pass

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        pass

    def restore_persisted_cache(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        pass

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        return self.record

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        self.saved = record


@pytest.mark.asyncio
async def test_refresh_persists_successful_record_and_reports_model_count() -> None:
    record = LiteLLMCatalogCacheRecord(catalog={"gpt-4o": 128000}, fetched_at=datetime.now(UTC))
    catalog = StubCatalogAdmin(record)
    uow = StubUnitOfWork()

    result = await RefreshLlmCatalogUseCase(uow, catalog).execute(RefreshLlmCatalogUseCaseRequest())

    assert result.refreshed is True
    assert result.model_count == 1
    assert await uow.litellm_catalog_cache.get() == record
    assert catalog.saved == record
    uow.assert_committed()


@pytest.mark.asyncio
async def test_refresh_failure_reports_unknown_without_persisting() -> None:
    uow = StubUnitOfWork()
    result = await RefreshLlmCatalogUseCase(uow, StubCatalogAdmin(None)).execute(RefreshLlmCatalogUseCaseRequest())

    assert result.refreshed is False
    assert result.model_count == 0
    assert await uow.litellm_catalog_cache.get() is None


@pytest.mark.asyncio
async def test_persistence_failure_raises_internal_error_without_marking_saved() -> None:
    record = LiteLLMCatalogCacheRecord(catalog={"gpt-4o": 128000}, fetched_at=datetime.now(UTC))
    catalog = StubCatalogAdmin(record)
    uow = StubUnitOfWork()
    failing_repository = AsyncMock(spec=LiteLLMCatalogCacheRepositoryInterface)
    failing_repository.upsert.side_effect = RuntimeError("db unavailable")
    uow._litellm_catalog_cache = failing_repository

    with pytest.raises(AppException) as exc_info:
        await RefreshLlmCatalogUseCase(uow, catalog).execute(RefreshLlmCatalogUseCaseRequest())

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert catalog.saved is None
