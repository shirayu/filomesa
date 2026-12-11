"""Tests for startup components with guarded fake-provider support."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.infrastructure.server.startup_components import initialize_catalog, initialize_provider_registry


@pytest.mark.asyncio
async def test_initialize_catalog_fake_mode_skips_persisted_loaders(app: FastAPI) -> None:
    app.state.httpx_client = object()
    load_settings = AsyncMock()
    load_cache = AsyncMock()

    with patch(
        "filomesa.infrastructure.providers.litellm_context_catalog.LiteLLMContextCatalogClient"
    ) as catalog_client:
        await initialize_catalog(
            app,
            fake_startup=object(),
            load_settings=load_settings,
            load_cache=load_cache,
        )

    load_settings.assert_not_awaited()
    load_cache.assert_not_awaited()
    catalog_client.assert_called_once()
    assert catalog_client.call_args.kwargs["initial_cache"] is None
    assert app.state.litellm_context_catalog_client is catalog_client.return_value


@pytest.mark.asyncio
async def test_initialize_provider_registry_fake_mode_uses_fake_registrar(app: FastAPI) -> None:
    load_provider_configs = AsyncMock()
    register_providers = MagicMock()
    register_fake_provider = MagicMock()
    fake_startup = object()

    await initialize_provider_registry(
        app,
        fake_startup=fake_startup,
        load_provider_configs=load_provider_configs,
        register_providers=register_providers,
        register_fake_provider=register_fake_provider,
    )

    register_fake_provider.assert_called_once_with(app, fake_startup)
    load_provider_configs.assert_not_awaited()
    register_providers.assert_not_called()
