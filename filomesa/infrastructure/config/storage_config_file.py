"""Permission-checked operator configuration source for external S3."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from pydantic_settings import PydanticBaseSettingsSource

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException

STORAGE_CONFIG_FILE_ENV_VAR = "FILOMESA_STORAGE_CONFIG_FILE"
_ALLOWED_KEYS = frozenset(
    {
        "bucket",
        "endpoint_url",
        "region",
        "presigned_url_expires_seconds",
        "access_key_id_file",
        "secret_access_key_file",
    }
)


class StorageConfigFileSource(PydanticBaseSettingsSource):
    """Load S3 settings and secret-file paths from an operator TOML file."""

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        return None, "", False

    def __call__(self) -> dict[str, Any]:
        raw_path = os.environ.get(STORAGE_CONFIG_FILE_ENV_VAR)
        if not raw_path:
            return {}
        path = Path(raw_path)
        if not path.exists():
            return {}
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{path} must be a regular owner-only file (run: chmod 600 {path})",
            )
        try:
            payload = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{path} is not valid TOML: {exc}",
            ) from exc
        if set(payload) - _ALLOWED_KEYS:
            unknown = sorted(set(payload) - _ALLOWED_KEYS)
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{path} has unknown keys: {', '.join(unknown)}",
            )
        result = dict(payload)
        for key in ("access_key_id_file", "secret_access_key_file"):
            if key in result:
                secret_path = Path(str(result[key]))
                if not secret_path.is_absolute():
                    secret_path = path.parent / secret_path
                result[key] = secret_path
        return {"storage": result}


__all__ = ["STORAGE_CONFIG_FILE_ENV_VAR", "StorageConfigFileSource"]
