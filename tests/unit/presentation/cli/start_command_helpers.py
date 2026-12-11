from pydantic import SecretStr

from filomesa.domain.value_objects.system_config import CookieSameSite, SystemConfig
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_models import (
    EnvironmentApiSettings,
    EnvironmentAuthSettings,
    EnvironmentRuntimeWriteSettings,
)
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.models import Settings
from filomesa.infrastructure.config.settings_composer import SettingsComposer

_DATABASE_URL = "postgresql+asyncpg://filomesa:password@localhost:5432/filomesa"


def make_settings() -> Settings:
    return _compose_settings({})


def make_settings_with_auth(**kwargs: object) -> Settings:
    return _compose_settings(kwargs)


def _compose_settings(auth_overrides: dict[str, object]) -> Settings:
    auth = EnvironmentAuthSettings(
        cookie_secure=True,
        cookie_same_site=CookieSameSite.LAX,
        refresh_token_expire_seconds=2_592_000,
        refresh_token_hash_pepper=SecretStr("test-pepper-00000000000000000000"),
        auth_session_token_hash_pepper=SecretStr("test-session-pepper-0000000000000"),
    ).model_copy(update=auth_overrides)
    environment = EnvironmentSettings(
        api=EnvironmentApiSettings(host="config-host", port=8100),
        auth=auth,
        runtime_write=EnvironmentRuntimeWriteSettings(
            epoch_token=SecretStr("test-runtime-write-token-000000000000000000000"),
        ),
        storage=EnvironmentStorageSettings(
            bucket="test-media",
        ),
    )
    system_config = SystemConfig()
    return SettingsComposer().compose(
        system_config,
        environment,
        DatabaseBootstrapSettings(database_url=_DATABASE_URL),
    )
