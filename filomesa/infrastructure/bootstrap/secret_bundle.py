"""Persistent, fail-closed deployment secret bundle management."""

from __future__ import annotations

import secrets
import stat
from collections.abc import Callable, Mapping
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from filomesa.domain.constants import SecretTokenSettings
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException

SECRET_BUNDLE_VERSION = "filomesa-secret-bundle-v2"
DEFAULT_RUNTIME_DATABASE_LOGIN = "filomesa_runtime_app"
DEFAULT_OPERATOR_DATABASE_LOGIN = "filomesa_operator_app"
_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600
_DISALLOWED_PERMISSION_BITS = stat.S_IRWXG | stat.S_IRWXO


class SecretBundleFile(StrEnum):
    """Closed set of files that may be present in a deployment bundle."""

    VERSION = "bundle-version"
    POSTGRES_PASSWORD = "postgres-password"
    RUNTIME_DATABASE_LOGIN = "runtime-database-login"
    RUNTIME_DATABASE_PASSWORD = "runtime-database-password"
    AUTH_REFRESH_PEPPER = "auth-refresh-token-hash-pepper"
    AUTH_SESSION_PEPPER = "auth-session-token-hash-pepper"
    RUNTIME_WRITE_EPOCH = "runtime-write-epoch-token"
    STORAGE_ACCESS_KEY = "storage-access-key-id"
    STORAGE_SECRET_KEY = "storage-secret-access-key"


class SecretBundleScope(StrEnum):
    """Deployment role that owns a closed set of secret bundle files."""

    PROVISIONING = "provisioning"
    RUNTIME = "runtime"


_PROVISIONING_FILES = (
    SecretBundleFile.VERSION,
    SecretBundleFile.POSTGRES_PASSWORD,
    SecretBundleFile.RUNTIME_DATABASE_LOGIN,
    SecretBundleFile.RUNTIME_DATABASE_PASSWORD,
)
_RUNTIME_FILES = (
    SecretBundleFile.VERSION,
    SecretBundleFile.AUTH_REFRESH_PEPPER,
    SecretBundleFile.AUTH_SESSION_PEPPER,
    SecretBundleFile.RUNTIME_WRITE_EPOCH,
    SecretBundleFile.STORAGE_ACCESS_KEY,
    SecretBundleFile.STORAGE_SECRET_KEY,
)
_FILES_BY_SCOPE = {
    SecretBundleScope.PROVISIONING: _PROVISIONING_FILES,
    SecretBundleScope.RUNTIME: _RUNTIME_FILES,
}


class SecretBundle(BaseModel):
    """Secret-free description of a validated bundle."""

    model_config = ConfigDict(frozen=True)

    root: Path
    version: str = Field(min_length=1)
    files: tuple[str, ...]

    def path(self, file: SecretBundleFile) -> Path:
        """Return the path for a known consumer file."""
        return self.root / file.value


class RuntimeDatabaseCredential(BaseModel):
    """Runtime database credential loaded from the owner-only secret bundle."""

    model_config = ConfigDict(frozen=True)

    login: str = Field(min_length=1)
    password: SecretStr


def _bundle_error(message: str) -> AppException:
    return AppException(ServerErrorCode.CONFIGURATION_ERROR, message=message)


def _check_directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise _bundle_error(f"Secret bundle path is not a directory: {path}")
    if path.stat().st_mode & _DISALLOWED_PERMISSION_BITS:
        raise _bundle_error(f"Secret bundle directory must be owner-only (run: chmod 700 {path})")


def _check_secret_file(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise _bundle_error(f"Secret bundle entry is not a regular file: {path.name}")
    if path.stat().st_mode & _DISALLOWED_PERMISSION_BITS:
        raise _bundle_error(f"Secret bundle entry must be owner-only: {path.name}")


def _read_bundle_file(root: Path, file: SecretBundleFile) -> str:
    path = root / file.value
    _check_secret_file(path)
    value = path.read_text(encoding="utf-8")
    if not value or value.endswith("\n") or not value.strip():
        raise _bundle_error(f"Secret bundle entry is empty or has invalid trailing data: {file.value}")
    return value


def _existing_bundle(root: Path, scope: SecretBundleScope) -> SecretBundle:
    entries = tuple(sorted(path.name for path in root.iterdir()))
    expected = tuple(sorted(file.value for file in _FILES_BY_SCOPE[scope]))
    if entries != expected:
        raise _bundle_error(
            "Secret bundle must be complete and contain only known files "
            f"(missing={sorted(set(expected) - set(entries))}, unknown={sorted(set(entries) - set(expected))}); "
            "recreate deployment state with the current bootstrap because existing credentials are not migrated"
        )
    if _read_bundle_file(root, SecretBundleFile.VERSION) != SECRET_BUNDLE_VERSION:
        raise _bundle_error("Secret bundle version is not supported")
    for file in _FILES_BY_SCOPE[scope]:
        if file is not SecretBundleFile.VERSION:
            _read_bundle_file(root, file)
    return SecretBundle(root=root, version=SECRET_BUNDLE_VERSION, files=expected)


def _write_file(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8", newline="")
    path.chmod(_FILE_MODE)


def _generated_values(scope: SecretBundleScope, generator: Callable[[], str]) -> Mapping[SecretBundleFile, str]:
    values: dict[SecretBundleFile, str] = {SecretBundleFile.VERSION: SECRET_BUNDLE_VERSION}
    files = _FILES_BY_SCOPE[scope]
    if scope is SecretBundleScope.PROVISIONING:
        values[SecretBundleFile.RUNTIME_DATABASE_LOGIN] = DEFAULT_RUNTIME_DATABASE_LOGIN
    for file in files:
        if file in (SecretBundleFile.VERSION, SecretBundleFile.RUNTIME_DATABASE_LOGIN):
            continue
        value = generator()
        if not value or "\n" in value:
            raise _bundle_error(f"Secret generator returned invalid data for {file.value}")
        values[file] = value
    if (
        scope is SecretBundleScope.RUNTIME
        and values[SecretBundleFile.AUTH_REFRESH_PEPPER] == values[SecretBundleFile.AUTH_SESSION_PEPPER]
    ):
        raise _bundle_error("Secret generator returned duplicate authentication peppers")
    return values


def _create_empty_bundle(root: Path, scope: SecretBundleScope, generator: Callable[[], str]) -> SecretBundle:
    values = _generated_values(scope, generator)
    staging = root.parent / f".{root.name}.staging-{secrets.token_hex(8)}"
    staging.mkdir(mode=_DIRECTORY_MODE)
    try:
        files = _FILES_BY_SCOPE[scope]
        for file in files:
            _write_file(staging / file.value, values[file])
        if root.exists():
            _check_directory(root)
            if tuple(root.iterdir()):
                raise _bundle_error("Secret bundle changed while it was being initialized")
            for file in files:
                (staging / file.value).replace(root / file.value)
            staging.rmdir()
        else:
            staging.replace(root)
    except Exception:
        for path in staging.iterdir() if staging.exists() else ():
            path.unlink()
        if staging.exists():
            staging.rmdir()
        raise
    return SecretBundle(
        root=root,
        version=SECRET_BUNDLE_VERSION,
        files=tuple(sorted(file.value for file in _FILES_BY_SCOPE[scope])),
    )


def ensure_secret_bundle(
    root: Path,
    scope: SecretBundleScope,
    *,
    generator: Callable[[], str] = lambda: secrets.token_urlsafe(SecretTokenSettings.SECRET_BUNDLE_TOKEN_ENTROPY_BYTES),
) -> SecretBundle:
    """Create a bundle only at an empty path, or validate an existing bundle.

    A partial, unknown, malformed, or permission-insecure directory never gets
    repaired or supplemented. This makes a retained volume mismatch visible to
    the operator instead of silently changing deployment credentials.
    """
    root = Path(root)
    if root.exists():
        _check_directory(root)
        if tuple(root.iterdir()):
            return _existing_bundle(root, scope)
        return _create_empty_bundle(root, scope, generator)
    root.parent.mkdir(parents=True, exist_ok=True)
    return _create_empty_bundle(root, scope, generator)


def read_secret_file(path: Path) -> str:
    """Read one owner-only secret file without exposing it in diagnostics."""
    _check_secret_file(path)
    value = path.read_text(encoding="utf-8")
    if not value or value.endswith("\n") or not value.strip():
        raise _bundle_error(f"Secret file is empty or has invalid trailing data: {path.name}")
    return value


def read_runtime_database_credential(root: Path) -> RuntimeDatabaseCredential:
    """Load the runtime database credential without placing it in process arguments."""
    bundle = _existing_bundle(Path(root), SecretBundleScope.PROVISIONING)
    login = read_secret_file(bundle.path(SecretBundleFile.RUNTIME_DATABASE_LOGIN))
    if login != DEFAULT_RUNTIME_DATABASE_LOGIN:
        raise _bundle_error("Secret bundle runtime database login does not match the deployment contract")
    return RuntimeDatabaseCredential(
        login=login,
        password=SecretStr(read_secret_file(bundle.path(SecretBundleFile.RUNTIME_DATABASE_PASSWORD))),
    )


__all__ = [
    "DEFAULT_OPERATOR_DATABASE_LOGIN",
    "DEFAULT_RUNTIME_DATABASE_LOGIN",
    "SECRET_BUNDLE_VERSION",
    "RuntimeDatabaseCredential",
    "SecretBundle",
    "SecretBundleFile",
    "SecretBundleScope",
    "ensure_secret_bundle",
    "read_secret_file",
    "read_runtime_database_credential",
]
