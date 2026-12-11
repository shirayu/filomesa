"""Tests for application lifecycle startup."""

from contextlib import ExitStack
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.database import models
from filomesa.infrastructure.server.lifecycle import lifespan


class TestStartup:
    """Test cases for application startup."""

    @staticmethod
    def _provider_config(*, is_active: bool) -> models.ProviderConfig:
        now = datetime.now(UTC)
        return models.ProviderConfig(
            id="primary",
            name="Primary",
            provider_type="openai_compatible",
            base_url="https://provider.example/v1",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )

    @pytest.mark.asyncio
    async def test_startup_succeeds_with_one_active_provider_without_default(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_provider_configs",
                new=AsyncMock(return_value=[self._provider_config(is_active=True)]),
            ),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert app.state.runtime_ready is True

    @pytest.mark.asyncio
    async def test_startup_succeeds_with_zero_active_providers(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_provider_configs",
                new=AsyncMock(return_value=[self._provider_config(is_active=False)]),
            ),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert app.state.runtime_ready is True
                assert app.state.provider_registry.list_provider_ids() == []

        assert not hasattr(app.state, "startup_report_transport_state")

    @pytest.mark.asyncio
    async def test_startup_initializes_database_manager(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup initializes DatabaseManager."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert hasattr(app.state, "db_manager")
                assert app.state.db_manager == mock_db_manager
                mock_db_manager.create_tables.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("failure_stage", "expected_kind", "expected_origin"),
        (
            ("load_app", "provider_configuration", "expected"),
            ("register_unexpected", "provider_configuration", "unexpected"),
        ),
    )
    async def test_startup_maps_provider_initialization_failures_to_safe_reports(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
        failure_stage: str,
        expected_kind: str,
        expected_origin: str,
    ) -> None:
        load_provider_configs = AsyncMock(return_value=[])
        register_providers = MagicMock()
        if failure_stage == "load_app":
            load_provider_configs.side_effect = AppException(ProviderErrorCode.NO_ACTIVE_PROVIDER, "provider detail")
        elif failure_stage == "register_unexpected":
            register_providers.side_effect = RuntimeError("provider registration detail")
        else:
            raise AssertionError(f"Unexpected failure stage: {failure_stage}")

        with ExitStack() as stack:
            stack.enter_context(
                patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager)
            )
            stack.enter_context(
                patch(
                    "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                    return_value=mock_database_provisioning_manager,
                )
            )
            stack.enter_context(
                patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client)
            )
            stack.enter_context(patch("filomesa.infrastructure.logging.setup_logging"))
            stack.enter_context(patch("filomesa.infrastructure.logging.get_logger"))
            stack.enter_context(
                patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=load_provider_configs)
            )
            stack.enter_context(
                patch(
                    "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                    new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
                )
            )
            stack.enter_context(
                patch("filomesa.infrastructure.server.lifecycle._register_providers", new=register_providers)
            )
            with pytest.raises(RuntimeError):
                async with lifespan(app):
                    pass

        report = app.state.startup_report_transport_state.primary
        assert report is not None
        assert report.kind.value == expected_kind
        assert report.origin.value == expected_origin

    @pytest.mark.asyncio
    async def test_startup_initializes_auth_config(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup initializes session auth configuration."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert hasattr(app.state, "auth_config")

    @pytest.mark.asyncio
    async def test_startup_checks_database_health(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup checks database health."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                mock_database_provisioning_manager.check_database_connection.assert_called_once()
                mock_database_provisioning_manager.check_installation_state.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_initializes_provider_registry(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup initializes the provider registry and chat service."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert hasattr(app.state, "provider_registry")
                assert hasattr(app.state, "chat_service")

    @pytest.mark.asyncio
    async def test_startup_does_not_create_provider_without_persisted_config(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
    ) -> None:
        """Startup must not create an implicit provider when the database has none."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI") as mock_openai_class,
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert app.state.provider_registry.list_provider_ids() == []

        mock_openai_class.assert_not_called()

    @pytest.mark.asyncio
    async def test_startup_initializes_shared_services(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Shared services should be initialized and stored on app state."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.logging.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                assert hasattr(app.state, "chat_service")
                assert hasattr(app.state.chat_service, "_llm_provider")
                assert hasattr(app.state, "encryption_service")
                assert hasattr(app.state, "password_service")
                assert hasattr(app.state, "litellm_context_catalog_client")

    @pytest.mark.asyncio
    async def test_startup_setups_logging(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Test that startup calls setup_logging."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.server.lifecycle.setup_logging") as mock_setup_logging,
            patch("filomesa.infrastructure.server.lifecycle.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app):
                mock_setup_logging.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_rejects_missing_refresh_token_pepper(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Startup must not fall back to any legacy auth secret for refresh token hashing."""
        app.state.settings.auth = app.state.settings.auth.model_copy(update={"refresh_token_hash_pepper": None})
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger"),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            assert app.state.settings.auth.refresh_token_hash_pepper is None
            with pytest.raises(RuntimeError, match="FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER is required"):
                async with lifespan(app):
                    pass
