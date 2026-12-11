"""Tests for reading the persisted LiteLLM catalog cache status."""

from datetime import UTC, datetime

import pytest

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.usecase.system_config.llm_catalog_status import (
    GetLlmCatalogStatusUseCase,
    GetLlmCatalogStatusUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_status_reports_persisted_fetch_metadata() -> None:
    fetched_at = datetime.now(UTC)
    record = LiteLLMCatalogCacheRecord(
        catalog={"gpt-4o": 128000, "gpt-4o-mini": 128000},
        fetched_at=fetched_at,
        fetch_url="https://example.com/catalog.json",
    )
    uow = StubUnitOfWork()
    await uow.litellm_catalog_cache.upsert(record)

    result = await GetLlmCatalogStatusUseCase(uow).execute(GetLlmCatalogStatusUseCaseRequest())

    assert result.fetched_at == fetched_at
    assert result.fetch_url == "https://example.com/catalog.json"
    assert result.model_count == 2


@pytest.mark.asyncio
async def test_status_reports_empty_when_never_fetched() -> None:
    uow = StubUnitOfWork()

    result = await GetLlmCatalogStatusUseCase(uow).execute(GetLlmCatalogStatusUseCaseRequest())

    assert result.fetched_at is None
    assert result.fetch_url is None
    assert result.model_count == 0
