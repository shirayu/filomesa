"""Tests for DeleteProviderUseCase."""

from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.usecase.provider.delete import DeleteProviderUseCase, DeleteProviderUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_delete_provider_not_found() -> None:
    """Deleting missing provider should raise PROVIDER_NOT_FOUND."""
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    cache = MagicMock(spec=ProviderModelListCacheInterface)
    usecase = DeleteProviderUseCase(
        unit_of_work=uow,
        provider_registry=registry,
        provider_model_list_cache=cache,
    )

    request = DeleteProviderUseCaseRequest(provider_id="missing")

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code == ProviderErrorCode.PROVIDER_NOT_FOUND
    cache.invalidate.assert_not_called()


@pytest.mark.asyncio
async def test_delete_provider_invalidates_after_commit() -> None:
    uow = StubUnitOfWork()
    existing = ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
    )
    await uow.provider_config_command.create(existing, None)
    registry = make_provider_registry()
    registry.register(existing.id, MagicMock(spec=LLMProviderInterface))
    cache = MagicMock(spec=ProviderModelListCacheInterface)

    def assert_invalidation_after_commit(provider_id: str) -> None:
        assert provider_id == existing.id
        uow.assert_committed()

    cache.invalidate.side_effect = assert_invalidation_after_commit
    usecase = DeleteProviderUseCase(
        unit_of_work=uow,
        provider_registry=registry,
        provider_model_list_cache=cache,
    )

    result = await usecase.execute(DeleteProviderUseCaseRequest(provider_id=existing.id))

    assert result.success is True
    assert registry.list_provider_ids() == []
    cache.invalidate.assert_called_once_with(existing.id)
