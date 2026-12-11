"""Load persisted provider configs and register them during startup."""

from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.database import models
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.logging import get_logger


async def load_litellm_catalog_settings(uow: UnitOfWorkInterface) -> LiteLLMCatalogSettings:
    """Read the persisted LiteLLM catalog settings, falling back to defaults when unset."""
    async with uow:
        config = await uow.system_config.get()
        await uow.commit()
    if config is None:
        return LiteLLMCatalogSettings()
    return config.llm_catalog


async def load_litellm_catalog_cache(uow: UnitOfWorkInterface) -> LiteLLMCatalogCacheRecord | None:
    """Read the persisted catalog record for startup TTL-aware restoration."""
    async with uow:
        record = await uow.litellm_catalog_cache.get()
        await uow.commit()
    return record


async def load_litellm_catalog_settings_for_startup(app: FastAPI) -> LiteLLMCatalogSettings:
    """Load LiteLLM catalog settings at startup, falling back to defaults on any failure."""

    def _startup_session_factory() -> AsyncSession:
        return AsyncSession(app.state.db_manager.engine)

    try:
        return await load_litellm_catalog_settings(SqlAlchemyUnitOfWork(_startup_session_factory))
    except Exception as exc:  # noqa: BLE001 - auxiliary settings restore must not block startup
        get_logger(__name__).warning("Failed to restore LiteLLM catalog settings at startup: %s", exc)
        return LiteLLMCatalogSettings()


async def load_litellm_catalog_cache_for_startup(app: FastAPI) -> LiteLLMCatalogCacheRecord | None:
    """Load the persisted LiteLLM catalog cache at startup, returning None on any failure."""

    def _startup_session_factory() -> AsyncSession:
        return AsyncSession(app.state.db_manager.engine)

    try:
        return await load_litellm_catalog_cache(SqlAlchemyUnitOfWork(_startup_session_factory))
    except Exception as exc:  # noqa: BLE001 - auxiliary cache restore must not block startup
        get_logger(__name__).warning("Failed to restore LiteLLM catalog cache at startup: %s", exc)
        return None


async def load_provider_configs(app: FastAPI) -> list[models.ProviderConfig]:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlmodel import select

    from filomesa.infrastructure.database import models

    async with AsyncSession(app.state.db_manager.engine) as session:
        result = await session.execute(select(models.ProviderConfig))
        return list(result.scalars().all())


def register_providers(
    app: FastAPI,
    provider_configs: list[models.ProviderConfig],
) -> None:
    from filomesa.domain.entities.provider_config import ProviderConfig
    from filomesa.infrastructure.providers.factory import create_llm_provider_from_config

    storage = getattr(app.state, "storage_service", None)

    for db_config in provider_configs:
        config = ProviderConfig.model_validate(db_config, from_attributes=True)
        provider = create_llm_provider_from_config(
            config,
            api_key=db_config.api_key,
            httpx_client=app.state.httpx_client,
            openai_http_client=app.state.openai_http_client,
            storage=storage,
        )
        app.state.provider_registry.register(
            config.id,
            provider,
            name=config.name,
            provider_type=ProviderType(config.provider_type),
            is_active=config.is_active,
        )


def register_fake_provider(app: FastAPI, fake_startup: object) -> None:
    """Register only the in-memory fake provider for a local app check process."""
    from filomesa.domain.entities.provider_config import ProviderConfig
    from filomesa.infrastructure.providers.factory import create_llm_provider_from_config
    from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup

    if not isinstance(fake_startup, BrowserCheckFakeStartup):
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "invalid fake startup configuration")
    config = ProviderConfig(
        id=fake_startup.provider_id,
        name="Local App Check Fake",
        provider_type=ProviderType.OPENAI_COMPATIBLE.value,
        base_url=fake_startup.upstream_url,
        model_management_url=fake_startup.upstream_url.removesuffix("/v1"),
        is_active=True,
    )
    provider = create_llm_provider_from_config(
        config,
        api_key="browser-check-fake",
        httpx_client=app.state.httpx_client,
        openai_http_client=app.state.openai_http_client,
        storage=getattr(app.state, "storage_service", None),
        supports_litellm_catalog=False,
    )
    app.state.provider_registry.register(
        config.id,
        provider,
        name=config.name,
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        is_active=True,
    )
