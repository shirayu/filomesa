"""Environment-owned runtime settings."""

from pathlib import Path
from typing import Any

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from filomesa.infrastructure.config.environment_models import (
    Environment,
    EnvironmentApiSettings,
    EnvironmentAuthSettings,
    EnvironmentMaintenanceSettings,
    EnvironmentRuntimeWriteSettings,
    EnvironmentSecurityHeaderSettings,
)
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.storage_settings import ensure_storage_settings_attempted, storage_settings_sources

_ENV_PREFIX = "FILOMESA_"


class EnvironmentSettings(BaseSettings):
    """Parse and validate only environment-owned runtime settings."""

    api: EnvironmentApiSettings = Field(default_factory=EnvironmentApiSettings)
    media_transform_endpoint: AnyHttpUrl | None = None
    auth: EnvironmentAuthSettings
    security_headers: EnvironmentSecurityHeaderSettings = Field(default_factory=EnvironmentSecurityHeaderSettings)
    runtime_write: EnvironmentRuntimeWriteSettings
    storage: EnvironmentStorageSettings
    maintenance: EnvironmentMaintenanceSettings = Field(default_factory=EnvironmentMaintenanceSettings)
    environment: Environment = Environment.PRODUCTION
    error_debug_details_enabled: bool = False
    workflow_presets_dir: Path = Path("data/presets")

    @model_validator(mode="before")
    @classmethod
    def _ensure_storage_attempted(cls, data: Any) -> Any:
        return ensure_storage_settings_attempted(data)

    model_config = SettingsConfigDict(
        env_prefix=_ENV_PREFIX,
        env_nested_delimiter="__",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
        **_: Any,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Use the shared runtime and operator storage source order."""
        return storage_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )
