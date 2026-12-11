"""Production Compose deployment state materialization."""

from __future__ import annotations

import secrets
from pathlib import Path
from urllib.parse import quote

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from filomesa.domain.constants import SecretTokenSettings
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import (
    DEFAULT_OPERATOR_DATABASE_LOGIN,
    SecretBundleFile,
    SecretBundleScope,
    ensure_secret_bundle,
    read_secret_file,
)
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value

_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600
_DATABASE_HOST = "db"
_DATABASE_PORT = 5432
_DATABASE_NAME = "filomesa"
_DATABASE_USER = "filomesa"


def materialize_compose_secrets(
    provisioning_bundle_root: Path,
    runtime_bundle_root: Path,
    provisioning_database_root: Path,
    runtime_database_root: Path,
) -> None:
    """Validate both secret bundles and materialize role-specific database URLs."""
    provisioning_bundle = ensure_secret_bundle(Path(provisioning_bundle_root), SecretBundleScope.PROVISIONING)
    ensure_secret_bundle(Path(runtime_bundle_root), SecretBundleScope.RUNTIME)
    provisioning_database_root = Path(provisioning_database_root)
    runtime_database_root = Path(runtime_database_root)

    postgres_password = read_secret_file(provisioning_bundle.path(SecretBundleFile.POSTGRES_PASSWORD))
    runtime_login = read_secret_file(provisioning_bundle.path(SecretBundleFile.RUNTIME_DATABASE_LOGIN))
    runtime_password = read_secret_file(provisioning_bundle.path(SecretBundleFile.RUNTIME_DATABASE_PASSWORD))
    _ensure_output_directory(provisioning_database_root / "provisioning")
    _ensure_output_directory(provisioning_database_root / "operator")
    _ensure_output_directory(runtime_database_root / "runtime")
    _write_output_file(
        provisioning_database_root / "provisioning" / "database-url",
        _database_url(_DATABASE_USER, postgres_password),
    )
    _write_output_file(
        runtime_database_root / "runtime" / "database-url",
        _database_url(runtime_login, runtime_password),
    )
    operator_url_path = provisioning_database_root / "operator" / "database-url"
    if operator_url_path.exists():
        _validate_operator_url(read_owner_only_value(operator_url_path, label="Operator database URL file"))
    else:
        _write_output_file(
            operator_url_path,
            _database_url(
                DEFAULT_OPERATOR_DATABASE_LOGIN,
                secrets.token_urlsafe(SecretTokenSettings.BOOTSTRAP_SECRET_ENTROPY_BYTES),
            ),
        )


def _compose_error(message: str) -> AppException:
    return AppException(ServerErrorCode.CONFIGURATION_ERROR, message=message)


def _ensure_output_directory(path: Path) -> None:
    if path.is_symlink() or path.exists() and not path.is_dir():
        raise _compose_error(f"Compose secret output path is not a directory: {path}")
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(_DIRECTORY_MODE)


def _write_output_file(path: Path, value: str) -> None:
    if path.is_symlink() or path.exists() and not path.is_file():
        raise _compose_error(f"Compose database URL output is not a regular file: {path}")
    path.write_text(value, encoding="utf-8", newline="")
    path.chmod(_FILE_MODE)


def _database_url(login: str, password: str) -> str:
    encoded_login = quote(login, safe="")
    encoded_password = quote(password, safe="")
    return f"postgresql+asyncpg://{encoded_login}:{encoded_password}@{_DATABASE_HOST}:{_DATABASE_PORT}/{_DATABASE_NAME}"


def _validate_operator_url(value: str) -> None:
    """Validate a retained operator URL without exposing its password."""
    try:
        parsed = make_url(value)
    except (ArgumentError, ValueError, TypeError) as exc:
        raise _compose_error("Operator database URL file contains an invalid database URL") from exc
    if parsed.username != DEFAULT_OPERATOR_DATABASE_LOGIN or not parsed.password:
        raise _compose_error("Operator database URL file does not match the deployment contract")


__all__ = ["materialize_compose_secrets"]
