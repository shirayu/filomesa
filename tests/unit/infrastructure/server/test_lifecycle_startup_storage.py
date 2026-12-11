"""Tests for lifecycle startup storage and token services."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI

from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.server.lifecycle import lifespan


async def _stub_recovery_sweep_runner(app: FastAPI) -> None:
    del app


class TestStartupStorage:
    """Test storage and token service initialization during application startup."""

    @pytest.mark.asyncio
    async def test_startup_initializes_token_services_when_peppers_set(
        self,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """Startup initializes refresh and auth session token services from explicit peppers."""
        from pydantic import SecretStr

        from tests.settings_factory import make_test_settings

        app_with_pepper = FastAPI()
        settings_with_pepper = make_test_settings()
        app_with_pepper.state.settings = settings_with_pepper.model_copy(
            update={
                "auth": settings_with_pepper.auth.model_copy(
                    update={"refresh_token_hash_pepper": SecretStr("my-secret-pepper-000000000000000")}
                )
            }
        )
        app_with_pepper.state.recovery_sweep_runner = _stub_recovery_sweep_runner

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
            async with lifespan(app_with_pepper):
                assert hasattr(app_with_pepper.state, "refresh_token_service")
                assert hasattr(app_with_pepper.state, "auth_session_token_service")

    @pytest.mark.asyncio
    async def test_startup_initializes_s3_storage(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """App state should hold the S3 storage service."""
        from pydantic import SecretStr

        from filomesa.infrastructure.config.models import StorageSettings
        from filomesa.infrastructure.storage.s3 import S3StorageService
        from tests.settings_factory import make_test_settings

        app_s3 = FastAPI()
        storage_settings = StorageSettings(
            bucket="my-bucket",
            endpoint_url="http://seaweedfs:8333",
            access_key_id=SecretStr("KEY"),
            secret_access_key=SecretStr("SEC"),
            region="auto",
            presigned_url_expires_seconds=3600,
        )
        settings = make_test_settings().model_copy(update={"storage": storage_settings})
        app_s3.state.settings = settings
        app_s3.state.recovery_sweep_runner = _stub_recovery_sweep_runner

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
        ):
            async with lifespan(app_s3):
                assert isinstance(app_s3.state.storage_service, S3StorageService)

    @pytest.mark.asyncio
    async def test_startup_raises_when_storage_health_check_fails(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """lifespan must raise RuntimeError when the storage health check fails."""
        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
            patch(
                "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
                new=AsyncMock(return_value=False),
            ),
        ):
            with pytest.raises(RuntimeError, match="Storage backend is not accessible"):
                async with lifespan(app):
                    pass

    @pytest.mark.asyncio
    async def test_startup_uses_default_presets_dir_when_unset(
        self,
        app: FastAPI,
        mock_db_manager: MagicMock,
        mock_database_provisioning_manager: MagicMock,
        mock_openai_client: MagicMock,
    ) -> None:
        """lifespan must use default presets dir when FILOMESA_WORKFLOW_PRESETS_DIR is unset."""
        import os

        with (
            patch("filomesa.infrastructure.database.connection.DatabaseManager", return_value=mock_db_manager),
            patch(
                "filomesa.infrastructure.database.provisioning.create_database_provisioning_manager",
                return_value=mock_database_provisioning_manager,
            ),
            patch("filomesa.infrastructure.providers.factory.AsyncOpenAI", return_value=mock_openai_client),
            patch("filomesa.infrastructure.logging.setup_logging"),
            patch("filomesa.infrastructure.server.lifecycle.get_logger", return_value=MagicMock()),
            patch("filomesa.infrastructure.server.lifecycle._load_provider_configs", new=AsyncMock(return_value=[])),
            patch(
                "filomesa.infrastructure.server.lifecycle._load_litellm_catalog_settings",
                new=AsyncMock(return_value=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")),
            ),
            patch.dict(os.environ, {}, clear=False),
        ):
            os.environ.pop("FILOMESA_WORKFLOW_PRESETS_DIR", None)
            async with lifespan(app):
                assert app.state.workflow_preset_repository is not None
