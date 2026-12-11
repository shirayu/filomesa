"""Tests for lifecycle helper functions."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest
from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings, SystemConfig
from filomesa.infrastructure.database import models
from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.infrastructure.server.lifecycle import cleanup_services
from filomesa.infrastructure.server.lifecycle_providers import (
    load_litellm_catalog_cache_for_startup,
    load_litellm_catalog_settings,
    load_litellm_catalog_settings_for_startup,
)
from filomesa.infrastructure.server.lifecycle_providers import (
    load_provider_configs as _load_provider_configs,
)
from filomesa.infrastructure.server.lifecycle_providers import register_fake_provider as _register_fake_provider
from filomesa.infrastructure.server.lifecycle_providers import (
    register_providers as _register_providers,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_load_litellm_catalog_settings_returns_default_when_config_missing() -> None:
    uow = StubUnitOfWork()

    result = await load_litellm_catalog_settings(uow)

    assert result == LiteLLMCatalogSettings()


@pytest.mark.asyncio
async def test_load_litellm_catalog_settings_returns_persisted_value() -> None:
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_catalog=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json", ttl_seconds=1800),
    )

    result = await load_litellm_catalog_settings(uow)

    assert result.fetch_url == "https://example.test/catalog.json"
    assert result.ttl_seconds == 1800


@pytest.mark.asyncio
async def test_load_litellm_catalog_settings_for_startup_falls_back_on_failure(app: FastAPI) -> None:
    with (
        patch(
            "filomesa.infrastructure.server.lifecycle_providers.load_litellm_catalog_settings",
            side_effect=RuntimeError("database unavailable"),
        ),
        patch("filomesa.infrastructure.server.lifecycle_providers.get_logger") as get_logger,
    ):
        result = await load_litellm_catalog_settings_for_startup(app)

    assert result == LiteLLMCatalogSettings()
    get_logger.return_value.warning.assert_called_once()


@pytest.mark.asyncio
async def test_load_litellm_catalog_cache_for_startup_returns_none_on_failure(app: FastAPI) -> None:
    with (
        patch(
            "filomesa.infrastructure.server.lifecycle_providers.load_litellm_catalog_cache",
            side_effect=RuntimeError("database unavailable"),
        ),
        patch("filomesa.infrastructure.server.lifecycle_providers.get_logger") as get_logger,
    ):
        result = await load_litellm_catalog_cache_for_startup(app)

    assert result is None
    get_logger.return_value.warning.assert_called_once()


@pytest.mark.asyncio
async def test_load_provider_configs_returns_empty_without_bootstrapping(app: FastAPI) -> None:
    """When no configs exist, startup must leave provider configuration empty."""
    app.state.db_manager = SimpleNamespace(engine=object())

    result = MagicMock()
    result.scalars.return_value.all.return_value = []

    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    session_cm = AsyncMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = None

    with patch("sqlalchemy.ext.asyncio.AsyncSession", return_value=session_cm):
        configs = await _load_provider_configs(app)

    assert configs == []
    session.add.assert_not_called()
    session.commit.assert_not_awaited()
    session.refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_load_provider_configs_returns_existing(app: FastAPI) -> None:
    """When configs exist, return them without bootstrapping."""
    app.state.db_manager = SimpleNamespace(engine=object())

    existing = models.ProviderConfig(
        id="existing",
        name="Existing",
        provider_type="openai_compatible",
        base_url="http://example",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        model_management_url=None,
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    result = MagicMock()
    result.scalars.return_value.all.return_value = [existing]

    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    session_cm = AsyncMock()
    session_cm.__aenter__.return_value = session
    session_cm.__aexit__.return_value = None

    with patch("sqlalchemy.ext.asyncio.AsyncSession", return_value=session_cm):
        configs = await _load_provider_configs(app)

    assert configs == [existing]
    session.add.assert_not_called()
    session.commit.assert_not_awaited()
    session.refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_cleanup_services_accepts_absent_optional_resources(app: FastAPI) -> None:
    """Cleanup must be idempotent when optional runtime resources were never initialized."""
    with (
        patch("filomesa.infrastructure.server.lifecycle.stop_maintenance_scheduler", new=AsyncMock()),
        patch("filomesa.infrastructure.server.lifecycle.stop_background_task_supervisor", new=AsyncMock()),
        patch("filomesa.infrastructure.server.media_runtime.close_media_runtime_transformers") as close_media,
    ):
        failures = await cleanup_services(app)

    assert failures == ()
    close_media.assert_called_once_with(app.state)


@pytest.mark.asyncio
async def test_cleanup_services_records_password_hasher_close_failure(app: FastAPI) -> None:
    """A password_hasher.close() failure must be recorded, not raised, so other cleanup proceeds."""
    app.state.password_hasher = MagicMock()
    app.state.password_hasher.close.side_effect = RuntimeError("boom")

    with (
        patch("filomesa.infrastructure.server.lifecycle.stop_maintenance_scheduler", new=AsyncMock()),
        patch("filomesa.infrastructure.server.lifecycle.stop_background_task_supervisor", new=AsyncMock()),
        patch("filomesa.infrastructure.server.media_runtime.close_media_runtime_transformers"),
    ):
        failures = await cleanup_services(app)

    assert failures == ("password-hasher:RuntimeError",)
    app.state.password_hasher.close.assert_called_once_with()


def test_register_providers_assigns_default_when_missing(app: FastAPI) -> None:
    """If no default exists, the first active provider becomes default."""
    app.state.httpx_client = object()
    app.state.openai_http_client = object()
    app.state.provider_registry = MagicMock()

    now = datetime.now(UTC)
    inactive_config = models.ProviderConfig(
        id="alpha",
        name="Alpha",
        provider_type="openai_compatible",
        base_url="http://alpha",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        model_management_url=None,
        is_active=False,
        created_at=now,
        updated_at=now,
    )
    active_config = models.ProviderConfig(
        id="beta",
        name="Beta",
        provider_type="openai_compatible",
        base_url="http://beta",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        stream_model_load_timeout_seconds=240,
        model_management_url=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    provider_mock = MagicMock()

    with (
        patch(
            "filomesa.infrastructure.providers.factory.create_llm_provider_from_config",
            return_value=provider_mock,
        ) as mock_from_config,
    ):
        _register_providers(app, [inactive_config, active_config])

    assert mock_from_config.call_count == 2
    registered_configs = {call.args[0].id: call.args[0] for call in mock_from_config.call_args_list}
    assert registered_configs["beta"].stream_model_load_timeout_seconds == 240
    app.state.provider_registry.register.assert_any_call(
        "alpha",
        provider_mock,
        name="Alpha",
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        is_active=False,
    )
    app.state.provider_registry.register.assert_any_call(
        "beta",
        provider_mock,
        name="Beta",
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        is_active=True,
    )


def test_register_providers_does_not_select_a_default(app: FastAPI) -> None:
    """Provider registration should not select a default provider."""
    app.state.httpx_client = object()
    app.state.openai_http_client = object()
    app.state.provider_registry = MagicMock()

    now = datetime.now(UTC)
    default_config = models.ProviderConfig(
        id="primary",
        name="Primary",
        provider_type="openai_compatible",
        base_url="http://primary",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        model_management_url=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    active_non_default = models.ProviderConfig(
        id="secondary",
        name="Secondary",
        provider_type="openai_compatible",
        base_url="http://secondary",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        model_management_url=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    provider_mock = MagicMock()
    with patch(
        "filomesa.infrastructure.providers.factory.create_llm_provider_from_config",
        return_value=provider_mock,
    ):
        _register_providers(app, [default_config, active_non_default])

    assert app.state.provider_registry.register.call_count == 2
    assert not any(call[0] == "set_default" for call in app.state.provider_registry.method_calls)


def test_register_providers_with_no_configs_does_not_create_in_memory_provider(app: FastAPI) -> None:
    """An empty persisted provider set must not receive a startup fallback."""
    app.state.httpx_client = object()
    app.state.openai_http_client = object()
    app.state.provider_registry = MagicMock()

    with patch("filomesa.infrastructure.providers.factory.create_llm_provider_from_config") as create_provider:
        _register_providers(app, [])

    create_provider.assert_not_called()
    app.state.provider_registry.register.assert_not_called()


def test_register_providers_with_no_active_provider_skips_default_selection(app: FastAPI) -> None:
    """When no provider is active, registration should not select a default."""
    app.state.httpx_client = object()
    app.state.openai_http_client = object()
    app.state.provider_registry = MagicMock()

    now = datetime.now(UTC)
    inactive_config = models.ProviderConfig(
        id="inactive",
        name="Inactive",
        provider_type="openai_compatible",
        base_url="http://inactive",
        api_key=None,
        timeout_seconds=10,
        stream_first_token_timeout_seconds=10,
        stream_inter_chunk_timeout_seconds=5,
        model_management_url=None,
        is_active=False,
        created_at=now,
        updated_at=now,
    )

    provider_mock = MagicMock()
    with patch(
        "filomesa.infrastructure.providers.factory.create_llm_provider_from_config",
        return_value=provider_mock,
    ):
        _register_providers(app, [inactive_config])

    app.state.provider_registry.register.assert_called_once()
    assert not any(call[0] == "set_default" for call in app.state.provider_registry.method_calls)


def test_register_fake_provider_registers_only_the_validated_fake(app: FastAPI) -> None:
    app.state.httpx_client = object()
    app.state.openai_http_client = object()
    app.state.provider_registry = MagicMock()
    fake_startup = BrowserCheckFakeStartup(
        upstream_url="http://127.0.0.1:49999/v1",
        provider_id="browser-check-provider",
    )
    provider_mock = MagicMock()

    with patch(
        "filomesa.infrastructure.providers.factory.create_llm_provider_from_config",
        return_value=provider_mock,
    ) as create_provider:
        _register_fake_provider(app, fake_startup)

    config = create_provider.call_args.args[0]
    assert config.id == fake_startup.provider_id
    assert config.base_url == fake_startup.upstream_url
    assert config.model_management_url == "http://127.0.0.1:49999"
    assert create_provider.call_args.kwargs == {
        "api_key": "browser-check-fake",
        "httpx_client": app.state.httpx_client,
        "openai_http_client": app.state.openai_http_client,
        "storage": None,
        "supports_litellm_catalog": False,
    }
    app.state.provider_registry.register.assert_called_once_with(
        "browser-check-provider",
        provider_mock,
        name="Local App Check Fake",
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        is_active=True,
    )


def test_register_fake_provider_rejects_unvalidated_startup(app: FastAPI) -> None:
    with pytest.raises(AppException, match="invalid fake startup configuration"):
        _register_fake_provider(app, object())


@pytest.mark.asyncio
async def test_cleanup_services_closes_openai_transport_once(app: FastAPI) -> None:
    app.state.openai_http_client = httpx2.AsyncClient()
    transport = app.state.openai_http_client

    with (
        patch("filomesa.infrastructure.server.lifecycle.stop_maintenance_scheduler", new=AsyncMock()),
        patch("filomesa.infrastructure.server.lifecycle.stop_background_task_supervisor", new=AsyncMock()),
        patch("filomesa.infrastructure.server.media_runtime.close_media_runtime_transformers"),
    ):
        failures = await cleanup_services(app)

    assert failures == ()
    assert transport.is_closed


@pytest.mark.asyncio
async def test_cleanup_services_closes_both_password_pools(app: FastAPI) -> None:
    app.state.password_hasher = MagicMock()
    app.state.login_password_hasher = MagicMock()
    app.state.login_password_hasher.close.side_effect = RuntimeError("login pool shutdown")

    with (
        patch("filomesa.infrastructure.server.lifecycle.stop_maintenance_scheduler", new=AsyncMock()),
        patch("filomesa.infrastructure.server.lifecycle.stop_background_task_supervisor", new=AsyncMock()),
        patch("filomesa.infrastructure.server.media_runtime.close_media_runtime_transformers"),
    ):
        failures = await cleanup_services(app)

    assert failures == ("login-password-hasher:RuntimeError",)
    app.state.password_hasher.close.assert_called_once_with()
    app.state.login_password_hasher.close.assert_called_once_with()
