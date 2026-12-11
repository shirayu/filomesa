"""Environment-backed settings required before runtime configuration is available."""

from pathlib import Path
from typing import Any, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from filomesa.infrastructure.config.deployment_config_file import (
    DeploymentConfigFileSource,
    deployment_config_file_path,
    read_owner_only_value,
)

CONFIG_FILE_PATH_ENV_VAR = "FILOMESA_BOOTSTRAP_CONFIG_FILE"
"""Names the operator config-file path. Internal wiring, not a duplicated default."""


class DatabaseBootstrapSettings(BaseSettings):
    """Settings required to connect to the system configuration database.

    Advanced/operator path: an explicit constructor argument takes priority
    over the environment, which takes priority over the optional TOML file at
    ``FILOMESA_BOOTSTRAP_CONFIG_FILE``. The standard path only sets the
    environment variable and never needs this file.
    """

    database_url: str = Field(min_length=1)
    database_url_file: Path | None = None

    model_config = SettingsConfigDict(
        env_prefix="FILOMESA_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @classmethod
    def from_resolved_url(cls, database_url: str) -> Self:
        """Validate a URL that has already been resolved by the caller.

        ``BaseSettings`` reads environment sources when it is constructed. A
        caller that has already resolved ``FILOMESA_DATABASE_URL_FILE`` must
        not re-read those sources, otherwise the resolved value and the file
        source are incorrectly treated as simultaneous inputs.
        """
        if not database_url:
            raise ValueError("database_url must not be empty")
        instance = cls.model_construct()
        validated = cls.__pydantic_validator__.validate_python(
            {"database_url": database_url},
            self_instance=instance,
        )
        assert isinstance(validated, cls)
        return validated

    @model_validator(mode="before")
    @classmethod
    def model_validate_file_source(cls, data: Any) -> Any:
        """Resolve the runtime URL file before required URL validation."""
        if not hasattr(data, "items"):
            return data
        values: dict[str, Any] = {}
        items: Any = data.items()
        for key, value in items:
            values[str(key)] = value
        if not values.get("database_url_file"):
            return values
        if values.get("database_url"):
            raise ValueError("database_url must use either a value or a file, not both")
        return {
            **values,
            "database_url": read_owner_only_value(Path(values["database_url_file"]), label="database URL file"),
        }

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
        """Rank sources: explicit kwargs, then environment/.env, then the operator file/secret mount."""
        config_file_source = DeploymentConfigFileSource(
            settings_cls,
            deployment_config_file_path(CONFIG_FILE_PATH_ENV_VAR),
        )
        return (init_settings, env_settings, dotenv_settings, config_file_source, file_secret_settings)
