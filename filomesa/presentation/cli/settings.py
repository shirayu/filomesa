import json
import os
from enum import StrEnum
from pathlib import Path
from typing import Protocol, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException


class CLIOutputFormat(StrEnum):
    """Supported default CLI output formats."""

    TEXT = "text"
    JSON = "json"


class CLISessionBehavior(StrEnum):
    """Supported default session persistence modes."""

    SAVE = "save"
    TEMP = "temp"


class CLIConfigKey(StrEnum):
    """Supported CLI-local config keys."""

    SERVER_URL = "server_url"
    OUTPUT_FORMAT = "output_format"
    DEFAULT_TEMP_MODE = "default_temp_mode"
    DEFAULT_SESSION_BEHAVIOR = "default_session_behavior"
    DEFAULT_MODEL = "default_model"


class CLISettings(BaseModel):
    """Persisted CLI-local settings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = 1
    output_format: CLIOutputFormat = CLIOutputFormat.TEXT
    default_temp_mode: bool = False
    default_session_behavior: CLISessionBehavior = CLISessionBehavior.SAVE
    default_model: str | None = None
    model_aliases: dict[str, str] = Field(default_factory=dict)

    @field_validator("default_model")
    @classmethod
    def _validate_default_model(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value or value != value.strip():
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "default_model must be a non-empty string without leading/trailing whitespace",
            )
        return value

    @field_validator("model_aliases")
    @classmethod
    def _validate_model_aliases(cls, value: dict[str, str]) -> dict[str, str]:
        normalized: dict[str, str] = {}
        for alias, model in value.items():
            if not alias or alias != alias.strip():
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "model alias must be a non-empty string without leading/trailing whitespace",
                )
            if "/" in alias:
                raise AppException(ValidationErrorCode.FIELD_INVALID, "model alias must not contain '/'")
            if not model or model != model.strip():
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "model alias target must be a non-empty string without leading/trailing whitespace",
                )
            normalized[alias] = model
        return normalized

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> CLISettings:
        return cls.model_validate(payload)

    def resolve_model_reference(self, value: str | None) -> str | None:
        if value is None:
            return None
        return self.model_aliases.get(value, value)


class CLISettingsStoreInterface(Protocol):
    """Interface for persisted CLI settings storage."""

    def load(self) -> CLISettings | None: ...  # pragma: no cover

    def save(self, settings: CLISettings) -> None: ...  # pragma: no cover

    def clear(self) -> None: ...  # pragma: no cover

    @property
    def settings_path(self) -> Path: ...  # pragma: no cover


class FileCLISettingsStore:
    """File-backed CLI settings storage."""

    def __init__(self, settings_path: Path | None = None) -> None:
        self._settings_path = settings_path or self.default_settings_path()

    @property
    def settings_path(self) -> Path:
        return self._settings_path

    def load(self) -> CLISettings | None:
        if not self.settings_path.exists():
            return None

        try:
            payload = json.loads(self.settings_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    message=f"Invalid CLI settings at {self.settings_path}",
                )
            return CLISettings.from_payload(cast(dict[str, object], payload))
        except (json.JSONDecodeError, ValidationError, AppException) as exc:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message=f"Invalid CLI settings at {self.settings_path}",
            ) from exc

    def save(self, settings: CLISettings) -> None:
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        payload = settings.model_dump_json(indent=2).encode("utf-8")
        fd = os.open(
            self.settings_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        try:
            with os.fdopen(fd, "wb") as file_obj:
                file_obj.write(payload)
            os.chmod(self.settings_path, 0o600)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def clear(self) -> None:
        if self.settings_path.exists():
            self.settings_path.unlink()

    @staticmethod
    def default_settings_path() -> Path:
        config_root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        return config_root / "filomesa" / "cli_settings.json"
