"""Operator config-file source for deployment-owned bootstrap settings.

This is an advanced-path alternative to environment variables. The standard
Compose path does not require this file; operators use it when they prefer a
persisted, permission-checked file over process environment variables. A
missing file is not an error: the source simply contributes nothing and
environment variables remain authoritative. An existing file that is
malformed, group/world-readable, or contains an unknown key is fail-closed, so
partial or unreviewed config never silently participates in startup.
"""

from __future__ import annotations

import os
import stat
import tomllib
from pathlib import Path
from typing import Any

from pydantic_settings import PydanticBaseSettingsSource

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException

_DISALLOWED_FILE_PERMISSION_BITS = stat.S_IRWXG | stat.S_IRWXO


def _check_file_permissions(path: Path) -> None:
    """Reject a config file readable or writable by group/other."""
    mode = path.stat().st_mode
    if mode & _DISALLOWED_FILE_PERMISSION_BITS:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message=f"{path} must not be readable or writable by group or other (run: chmod 600 {path})",
        )


class DeploymentConfigFileSource(PydanticBaseSettingsSource):
    """Read operator-owned deployment settings from a permission-checked TOML file."""

    def __init__(self, settings_cls: type[Any], toml_file: Path | None) -> None:
        super().__init__(settings_cls)
        self._toml_file = toml_file

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        # Unused: __call__ returns the full payload directly, matching pydantic_settings'
        # own file-backed sources (e.g. JsonConfigSettingsSource).
        return None, "", False

    def __call__(self) -> dict[str, Any]:
        if self._toml_file is None or not self._toml_file.exists():
            return {}

        _check_file_permissions(self._toml_file)

        try:
            payload = tomllib.loads(self._toml_file.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{self._toml_file} is not valid TOML: {exc}",
            ) from exc

        known_fields = set(self.settings_cls.model_fields)
        unknown_keys = set(payload) - known_fields
        if unknown_keys:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{self._toml_file} has unknown keys: {', '.join(sorted(unknown_keys))}",
            )

        return payload


def deployment_config_file_path(env_var_name: str) -> Path | None:
    """Resolve the operator config-file path from its dedicated path variable.

    The path variable itself is internal wiring, not a duplicated default: it
    names where the operator-managed file lives and carries no config value.
    """
    raw_path = os.environ.get(env_var_name)
    if not raw_path:
        return None
    return Path(raw_path)


def read_owner_only_value(path: Path, *, label: str) -> str:
    """Read one non-empty value from a regular owner-only file."""
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message=f"{label} must be a regular owner-only file",
        )
    try:
        value = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message=f"{label} could not be read",
        ) from exc
    if not value or not value.strip() or value.endswith("\n"):
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message=f"{label} must contain one non-empty value without a trailing newline",
        )
    return value
