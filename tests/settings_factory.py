"""Explicit final settings factory for tests that do not exercise composition."""

from pathlib import Path

from pydantic import SecretStr

from filomesa.domain.value_objects.system_config import CookieSameSite, SystemConfig
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_models import (
    EnvironmentApiSettings,
    EnvironmentAuthSettings,
    EnvironmentMaintenanceSettings,
    EnvironmentRuntimeWriteSettings,
    EnvironmentSecurityHeaderSettings,
)
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.models import Settings
from filomesa.infrastructure.config.settings_composer import SettingsComposer

DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://filomesa:password@localhost:5432/filomesa"
TEST_RUNTIME_WRITE_TOKEN = "test-runtime-write-token-000000000000000000000"


def make_test_settings(
    database_url: str = DEFAULT_TEST_DATABASE_URL,
    *,
    host: str = "localhost",
    port: int = 8000,
    system_config: SystemConfig | None = None,
    environment: EnvironmentSettings | None = None,
    epoch_token: str = TEST_RUNTIME_WRITE_TOKEN,
    hsts_enabled: bool = False,
) -> Settings:
    """Create complete settings without ambient environment access."""
    resolved_system_config = system_config or SystemConfig()
    resolved_environment = environment or EnvironmentSettings(
        api=EnvironmentApiSettings(host=host, port=port),
        auth=EnvironmentAuthSettings(
            cookie_secure=True,
            cookie_same_site=CookieSameSite.LAX,
            refresh_token_expire_seconds=2_592_000,
            refresh_token_hash_pepper=SecretStr("test-refresh-token-pepper-000000"),
            auth_session_token_hash_pepper=SecretStr("test-auth-session-pepper-00000000"),
        ),
        security_headers=EnvironmentSecurityHeaderSettings(allow_insecure_media_http=None, hsts_enabled=hsts_enabled),
        runtime_write=EnvironmentRuntimeWriteSettings(
            epoch_token=SecretStr(epoch_token),
        ),
        storage=EnvironmentStorageSettings(
            bucket="test-media",
        ),
        maintenance=EnvironmentMaintenanceSettings(),
        workflow_presets_dir=Path("/nonexistent/filomesa-test-presets"),
    )
    return SettingsComposer().compose(
        resolved_system_config,
        resolved_environment,
        DatabaseBootstrapSettings(database_url=database_url),
    )
