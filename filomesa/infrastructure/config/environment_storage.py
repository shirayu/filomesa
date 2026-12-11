"""Environment-owned object storage input models."""

import stat
from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator

from filomesa.domain.value_objects.identifiers import DurationSeconds


class StorageCredentialSource(StrEnum):
    """Credential source used by the storage adapter."""

    FILE = "secret_file"
    STATIC = "static_config"
    CHAIN = "credential_chain"


class EnvironmentStorageSettings(BaseModel):
    """Environment-owned S3-compatible object storage input."""

    bucket: str = Field(min_length=1)
    endpoint_url: str | None = None
    access_key_id: SecretStr | None = None
    secret_access_key: SecretStr | None = None
    access_key_id_file: Path | None = None
    secret_access_key_file: Path | None = None
    region: str = "auto"
    presigned_url_expires_seconds: DurationSeconds = Field(default=3600, gt=0)

    @field_validator("endpoint_url", "access_key_id", "secret_access_key", mode="before")
    @classmethod
    def normalize_empty_optional_values(cls, value: object) -> object:
        """Treat empty optional storage variables as omitted."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def resolve_secret_files(self) -> Self:
        """Read owner-only file credentials and reject partial file sources."""
        file_paths = (self.access_key_id_file, self.secret_access_key_file)
        if any(file_paths) and not all(file_paths):
            raise ValueError("S3 access_key_id_file and secret_access_key_file must be provided together")
        if not any(file_paths):
            return self
        if self.access_key_id is not None or self.secret_access_key is not None:
            raise ValueError("S3 credentials must use either secret files or static values, not both")
        self.access_key_id = SecretStr(_read_storage_secret_file(self.access_key_id_file))
        self.secret_access_key = SecretStr(_read_storage_secret_file(self.secret_access_key_file))
        return self

    @model_validator(mode="after")
    def validate_credentials(self) -> Self:
        """Require static S3 credentials to be supplied as a pair."""
        if (self.access_key_id is None) != (self.secret_access_key is None):
            raise ValueError("S3 access_key_id and secret_access_key must be provided together")
        return self

    @property
    def credential_source(self) -> StorageCredentialSource:
        """Return the selected credential source without exposing its value."""
        if self.access_key_id_file is not None:
            return StorageCredentialSource.FILE
        if self.access_key_id is not None:
            return StorageCredentialSource.STATIC
        return StorageCredentialSource.CHAIN


def _read_storage_secret_file(path: Path | None) -> str:
    if path is None or path.is_symlink() or not path.is_file():
        raise ValueError("S3 secret file must be a regular file")
    if path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ValueError("S3 secret file must be owner-only")
    value = path.read_text(encoding="utf-8")
    if not value or not value.strip() or value.endswith("\n"):
        raise ValueError("S3 secret file must contain one non-empty value without a trailing newline")
    return value


__all__ = ["EnvironmentStorageSettings", "StorageCredentialSource"]
