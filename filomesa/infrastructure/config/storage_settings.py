"""Shared runtime and operator resolution for environment-owned storage settings."""

from typing import Any

from pydantic import TypeAdapter, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.config.storage_config_file import StorageConfigFileSource

_RAW_SETTINGS_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


def ensure_storage_settings_attempted(data: Any) -> Any:
    """Make missing storage configuration errors point at the storage contract."""
    settings_data = _RAW_SETTINGS_ADAPTER.validate_python(data)
    if "storage" not in settings_data:
        return {**settings_data, "storage": {}}
    return settings_data


def storage_settings_sources(
    settings_cls: type[BaseSettings],
    init_settings: PydanticBaseSettingsSource,
    env_settings: PydanticBaseSettingsSource,
    dotenv_settings: PydanticBaseSettingsSource,
    file_secret_settings: PydanticBaseSettingsSource,
) -> tuple[PydanticBaseSettingsSource, ...]:
    """Keep runtime and standalone storage resolution on one source order."""
    return (
        init_settings,
        env_settings,
        dotenv_settings,
        StorageConfigFileSource(settings_cls),
        file_secret_settings,
    )


def map_environment_storage_settings(environment: EnvironmentStorageSettings) -> StorageSettings:
    """Map the shared environment storage contract into adapter settings."""
    return StorageSettings(
        bucket=environment.bucket,
        endpoint_url=environment.endpoint_url,
        access_key_id=environment.access_key_id,
        secret_access_key=environment.secret_access_key,
        region=environment.region,
        presigned_url_expires_seconds=environment.presigned_url_expires_seconds,
    )


class StorageOnlyEnvironmentSettings(BaseSettings):
    """Resolve the runtime storage settings without requiring database settings."""

    storage: EnvironmentStorageSettings

    @model_validator(mode="before")
    @classmethod
    def ensure_storage_attempted(cls, data: Any) -> Any:
        return ensure_storage_settings_attempted(data)

    model_config = SettingsConfigDict(
        env_prefix="FILOMESA_",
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
        return storage_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )


def resolve_storage_settings() -> StorageSettings:
    """Resolve effective runtime storage settings without unrelated app settings."""
    resolved: StorageOnlyEnvironmentSettings = StorageOnlyEnvironmentSettings.model_validate({})
    return map_environment_storage_settings(resolved.storage)


__all__ = [
    "StorageOnlyEnvironmentSettings",
    "ensure_storage_settings_attempted",
    "map_environment_storage_settings",
    "resolve_storage_settings",
    "storage_settings_sources",
]
