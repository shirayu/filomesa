"""Tests for final settings."""

import pytest
from pydantic import BaseModel, SecretStr, ValidationError

from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.config.maintenance import (
    CleanupExpiredPendingMediaJobSettings,
    CleanupOldSessionsJobSettings,
    CleanupOrphanedMediaJobSettings,
    MaintenanceSettings,
    ScanMediaIntegrityJobSettings,
)
from filomesa.infrastructure.config.models import (
    ApiSettings,
    AuthSettings,
    ChatStreamingSettings,
    CorsSettings,
    DatabaseSettings,
    LLMProviderSettings,
    LoggingSettings,
    SecurityHeaderSettings,
    Settings,
    StorageSettings,
)
from filomesa.infrastructure.config.settings import run_async


class TestSettingsModels:
    """Test the explicit final settings contract."""

    @pytest.mark.parametrize(
        "model",
        [
            ApiSettings,
            CorsSettings,
            AuthSettings,
            SecurityHeaderSettings,
            LLMProviderSettings,
            DatabaseSettings,
            LoggingSettings,
            StorageSettings,
            ChatStreamingSettings,
            CleanupOldSessionsJobSettings,
            CleanupExpiredPendingMediaJobSettings,
            ScanMediaIntegrityJobSettings,
            CleanupOrphanedMediaJobSettings,
            MaintenanceSettings,
            Settings,
        ],
    )
    def test_all_final_model_fields_are_required(self, model: type[BaseModel]) -> None:
        """Final settings cannot silently obtain values from defaults."""
        assert model.model_fields
        assert all(field.is_required() for field in model.model_fields.values())

    def test_settings_does_not_read_process_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Final settings remain explicit even when matching environment variables exist."""
        monkeypatch.setenv("FILOMESA_DATABASE_URL", "postgresql+asyncpg://environment/database")
        monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")

        with pytest.raises(ValidationError, match="api"):
            Settings()  # pyright: ignore[reportCallIssue]  # Missing fields are the contract under test.

    def test_cors_rejects_wildcard_with_credentials(self) -> None:
        """Credentialed CORS cannot allow a wildcard origin."""
        with pytest.raises(ValidationError, match="wildcard origin"):
            CorsSettings(
                origins=["*"],
                credentials=True,
                methods=["*"],
                headers=["*"],
            )

    def test_auth_rejects_same_site_none_without_secure(self) -> None:
        """SameSite=None requires secure cookies in the final model."""
        with pytest.raises(ValidationError, match="SameSite=None"):
            AuthSettings(
                access_session_expire_seconds=600,
                refresh_token_expire_seconds=2_592_000,
                cookie_secure=False,
                cookie_same_site=CookieSameSite.NONE,
                cookie_domain=None,
                refresh_token_hash_pepper=SecretStr("test-pepper-00000000000000000000"),
                auth_session_token_hash_pepper=SecretStr("test-session-pepper-0000000000000"),
            )

    def test_auth_rejects_matching_token_hash_peppers(self) -> None:
        """Final auth settings require independently generated token hash peppers."""
        pepper = SecretStr("shared-token-pepper-000000000000")

        with pytest.raises(ValidationError, match="must be different"):
            AuthSettings(
                access_session_expire_seconds=600,
                refresh_token_expire_seconds=2_592_000,
                cookie_secure=True,
                cookie_same_site=CookieSameSite.LAX,
                cookie_domain=None,
                refresh_token_hash_pepper=pepper,
                auth_session_token_hash_pepper=pepper,
            )

    def test_storage_rejects_missing_bucket(self) -> None:
        """Final storage settings require an S3 bucket."""
        with pytest.raises(ValidationError, match="bucket"):
            StorageSettings(
                bucket="",
                endpoint_url=None,
                access_key_id=None,
                secret_access_key=None,
                region="auto",
                presigned_url_expires_seconds=3600,
            )

    @pytest.mark.asyncio
    async def test_run_async_uses_worker_thread_inside_running_loop(self) -> None:
        """Synchronous startup hooks can run async factories even when a loop is active."""

        async def _factory() -> str:
            return "loaded"

        assert run_async(_factory) == "loaded"
