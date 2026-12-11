"""Integration tests for provider configuration use cases."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from unittest.mock import MagicMock

import httpx2
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.llm_provider_factory import LLMProviderFactory
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.providers.factory import create_llm_provider_from_config
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.provider import (
    CreateProviderUseCase,
    CreateProviderUseCaseRequest,
    DeleteProviderUseCase,
    DeleteProviderUseCaseRequest,
    ListProvidersUseCase,
    ListProvidersUseCaseRequest,
    UpdateProviderUseCase,
    UpdateProviderUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry


@pytest_asyncio.fixture
async def db_engine(integration_database_url: str) -> AsyncIterator[AsyncEngine]:
    """Provide a PostgreSQL engine for integration tests."""
    engine = create_async_engine(integration_database_url, echo=False)
    yield engine
    await engine.dispose()


@pytest.fixture
def uow_factory(db_engine: AsyncEngine) -> Callable[[], SqlAlchemyUnitOfWork]:
    """Provide a factory to create new UoW instances with fresh sessions."""

    def factory() -> SqlAlchemyUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_engine)

        return SqlAlchemyUnitOfWork(session_factory)

    return factory


@pytest.fixture
def provider_registry() -> ProviderRegistry:
    """Provide a fresh ProviderRegistry for each test."""
    return make_provider_registry()


@pytest.fixture
def httpx_client() -> httpx2.AsyncClient:
    """Provide a mock httpx client."""
    return MagicMock(spec=httpx2.AsyncClient)


def _provider_factory_adapter(httpx_client: httpx2.AsyncClient) -> LLMProviderFactory:
    """Capture the fixture client in a composition-root factory closure."""

    def build_provider(config: ProviderConfig, api_key: str | None) -> LLMProviderInterface:
        return create_llm_provider_from_config(config, api_key=api_key, httpx_client=httpx_client)

    return build_provider


@pytest.mark.asyncio
async def test_provider_crud_flow(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    provider_registry: ProviderRegistry,
    httpx_client: httpx2.AsyncClient,
) -> None:
    """Create, update, list, and delete provider configs via use cases."""
    p = uuid.uuid4().hex[:8]
    pid_openai, pid_anthropic = f"openai-{p}", f"anthropic-{p}"

    create_usecase = CreateProviderUseCase(uow_factory(), provider_registry, _provider_factory_adapter(httpx_client))

    await create_usecase.execute(
        CreateProviderUseCaseRequest(
            id=pid_openai,
            name="OpenAI",
            provider_type="openai_compatible",
            base_url="https://api.openai.com/v1",
            is_active=True,
        )
    )

    # Need fresh usecase for second create (UoW is single-use)
    create_usecase2 = CreateProviderUseCase(uow_factory(), provider_registry, _provider_factory_adapter(httpx_client))
    created_anthropic = await create_usecase2.execute(
        CreateProviderUseCaseRequest(
            id=pid_anthropic,
            name="Anthropic",
            provider_type="openai_compatible",
            base_url="https://api.anthropic.com/v1",
            is_active=False,
        )
    )

    assert created_anthropic.provider.is_active is False

    # Verify providers are registered in runtime registry
    assert pid_openai in provider_registry.list_provider_ids()
    # anthropic is inactive, so not in active list
    assert pid_anthropic not in provider_registry.list_provider_ids()

    list_usecase_all = ListProvidersUseCase(uow_factory())
    all_providers = await list_usecase_all.execute(ListProvidersUseCaseRequest(include_inactive=True))
    all_ids = {provider.id for provider in all_providers.providers}
    assert {pid_openai, pid_anthropic}.issubset(all_ids)

    list_usecase_active = ListProvidersUseCase(uow_factory())
    active_providers = await list_usecase_active.execute(ListProvidersUseCaseRequest(include_inactive=False))
    active_ids = [provider.id for provider in active_providers.providers]
    assert pid_openai in active_ids
    assert pid_anthropic not in active_ids

    update_usecase2 = UpdateProviderUseCase(uow_factory(), provider_registry, _provider_factory_adapter(httpx_client))
    updated = await update_usecase2.execute(
        UpdateProviderUseCaseRequest(
            provider_id=pid_anthropic,
            is_active=True,
        )
    )
    assert updated.provider.is_active is True

    # Verify registry was updated
    assert pid_anthropic in provider_registry.list_provider_ids()

    list_usecase_after = ListProvidersUseCase(uow_factory())
    active_after_update = await list_usecase_after.execute(ListProvidersUseCaseRequest(include_inactive=False))
    active_after_ids = {provider.id for provider in active_after_update.providers}
    assert {pid_openai, pid_anthropic}.issubset(active_after_ids)

    delete_usecase2 = DeleteProviderUseCase(uow_factory(), provider_registry)
    delete_response = await delete_usecase2.execute(DeleteProviderUseCaseRequest(provider_id=pid_anthropic))
    assert delete_response.success is True

    # Verify provider was unregistered from runtime registry
    assert pid_anthropic not in provider_registry.list_provider_ids()


@pytest.mark.asyncio
async def test_create_provider_syncs_to_registry(
    uow_factory: Callable[[], SqlAlchemyUnitOfWork],
    provider_registry: ProviderRegistry,
    httpx_client: httpx2.AsyncClient,
) -> None:
    """Verify that CreateProviderUseCase registers provider in runtime registry."""
    p = uuid.uuid4().hex[:8]
    pid_openai = f"openai-{p}"

    create_usecase = CreateProviderUseCase(uow_factory(), provider_registry, _provider_factory_adapter(httpx_client))

    # Registry should be empty initially
    assert provider_registry.list_provider_ids() == []

    await create_usecase.execute(
        CreateProviderUseCaseRequest(
            id=pid_openai,
            name="OpenAI",
            provider_type="openai_compatible",
            base_url="https://api.openai.com/v1",
            is_active=True,
        )
    )

    # Provider should be in the active registry
    assert pid_openai in provider_registry.list_provider_ids()
