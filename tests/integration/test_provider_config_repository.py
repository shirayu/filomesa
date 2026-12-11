"""Integration tests for ProviderConfigRepositoryImpl and UoW access."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.infrastructure.database.repositories.provider_config import ProviderConfigRepositoryImpl
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


@pytest_asyncio.fixture
async def db_engine(integration_database_url: str) -> AsyncIterator[AsyncEngine]:
    """Provide a PostgreSQL engine for integration tests."""
    engine = create_async_engine(integration_database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> Callable[[], AsyncSession]:
    """Provide a factory to create new AsyncSession instances."""

    def factory() -> AsyncSession:
        return AsyncSession(db_engine)

    return factory


def _build_config(
    provider_id: str,
    *,
    name: str = "Provider",
    provider_type: str = "openai_compatible",
    base_url: str = "https://example.com/v1",
    is_active: bool = True,
) -> ProviderConfig:
    """Create a ProviderConfig helper for tests."""
    return ProviderConfig(
        id=provider_id,
        name=name,
        provider_type=provider_type,
        base_url=base_url,
        is_active=is_active,
    )


@pytest.mark.asyncio
async def test_provider_config_repository_get_api_key(session_factory: Callable[[], AsyncSession]) -> None:
    """get_api_key should return stored value."""
    p = uuid.uuid4().hex[:8]
    session = session_factory()
    repo = ProviderConfigRepositoryImpl(session)

    await repo.create(_build_config(f"openai-{p}"), api_key="secret-key")
    await session.commit()

    assert await repo.get_api_key(f"openai-{p}") == "secret-key"

    await session.close()


@pytest.mark.asyncio
async def test_provider_config_repository_round_trips_llama_cpp_type(
    session_factory: Callable[[], AsyncSession],
) -> None:
    """llama_cpp provider type should persist and reload unchanged."""
    pid = f"llama-cpp-{uuid.uuid4().hex[:8]}"
    session = session_factory()
    repo = ProviderConfigRepositoryImpl(session)

    await repo.create(
        _build_config(pid, provider_type="llama_cpp", base_url="http://localhost:8080/v1"),
        api_key=None,
    )
    await session.commit()

    loaded = await repo.get_by_id(pid)
    assert loaded is not None
    assert loaded.provider_type == "llama_cpp"
    assert loaded.model_management_url is None

    await session.close()


@pytest.mark.asyncio
async def test_provider_config_repository_update_api_key_flag(session_factory: Callable[[], AsyncSession]) -> None:
    """update should respect update_api_key flag."""
    p = uuid.uuid4().hex[:8]
    pid = f"openai-{p}"
    session = session_factory()
    repo = ProviderConfigRepositoryImpl(session)

    await repo.create(_build_config(pid, name="OpenAI"), api_key="secret-1")
    await session.commit()

    updated = _build_config(pid, name="OpenAI v2")
    await repo.update(updated, api_key="secret-2", update_api_key=False)
    await session.commit()

    assert await repo.get_api_key(pid) == "secret-1"

    updated_again = _build_config(pid, name="OpenAI v3")
    await repo.update(updated_again, api_key="secret-3", update_api_key=True)
    await session.commit()

    assert await repo.get_api_key(pid) == "secret-3"

    await session.close()


@pytest.mark.asyncio
async def test_provider_config_repository_update_missing(session_factory: Callable[[], AsyncSession]) -> None:
    """update should raise ValueError when provider does not exist."""
    session = session_factory()
    repo = ProviderConfigRepositoryImpl(session)

    with pytest.raises(ValueError):
        await repo.update(_build_config("missing"), api_key=None, update_api_key=False)

    await session.close()


@pytest.mark.asyncio
async def test_provider_config_repository_delete_missing(session_factory: Callable[[], AsyncSession]) -> None:
    """delete should raise ValueError when provider does not exist."""
    session = session_factory()
    repo = ProviderConfigRepositoryImpl(session)

    with pytest.raises(ValueError):
        await repo.delete("missing")

    await session.close()


@pytest.mark.asyncio
async def test_uow_provider_config_access_requires_context(db_engine: AsyncEngine) -> None:
    """Accessing provider_config repos before __aenter__ should raise RuntimeError."""

    def _session_factory() -> AsyncSession:
        return AsyncSession(db_engine)

    uow = SqlAlchemyUnitOfWork(_session_factory)

    with pytest.raises(RuntimeError):
        _ = uow.provider_config_query

    with pytest.raises(RuntimeError):
        _ = uow.provider_config_command
