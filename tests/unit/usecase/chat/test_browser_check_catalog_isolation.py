"""Regression tests for fake browser-check catalog isolation."""

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRepositoryInterface
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.usecase.chat.list_model_catalog import ListModelCatalogUseCase, ListModelCatalogUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_model_catalog import StubProvider, _model
from tests.unit.usecase.chat.test_list_models import StubProvider as ListModelsStubProvider
from tests.unit.usecase.chat.test_list_models import _make_model, _make_use_case, _request


@pytest.mark.asyncio
async def test_model_list_without_litellm_client_does_not_read_or_write_persisted_cache(
    chat_domain_service: ChatDomainService,
) -> None:
    provider = ListModelsStubProvider(models=[_make_model("gpt-4")], supports_litellm_catalog=True)
    uow = StubUnitOfWork()
    cache = AsyncMock(spec=LiteLLMCatalogCacheRepositoryInterface)
    cache.get.side_effect = AssertionError("fake mode must not read catalog cache")
    cache.upsert.side_effect = AssertionError("fake mode must not write catalog cache")
    uow._litellm_catalog_cache = cache
    use_case = _make_use_case(chat_domain_service, {"openai": provider}, uow=uow, litellm_catalog=None)

    await use_case.execute(_request())

    cache.get.assert_not_awaited()
    cache.upsert.assert_not_awaited()


@pytest.mark.asyncio
async def test_model_catalog_without_litellm_client_does_not_read_or_write_persisted_cache() -> None:
    uow = StubUnitOfWork()
    cache = AsyncMock(spec=LiteLLMCatalogCacheRepositoryInterface)
    cache.get.side_effect = AssertionError("fake mode must not read catalog cache")
    cache.upsert.side_effect = AssertionError("fake mode must not write catalog cache")
    uow._litellm_catalog_cache = cache
    registry = make_provider_registry()
    registry.register("local", StubProvider(models=[_model("gpt-4o")]))

    await ListModelCatalogUseCase(uow, registry, None).execute(ListModelCatalogUseCaseRequest(user_id=uuid.uuid4()))

    cache.get.assert_not_awaited()
    cache.upsert.assert_not_awaited()
