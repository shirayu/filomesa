"""Fail-closed recovery of the runtime write epoch token for a retained database."""

from __future__ import annotations

import os
import secrets
import stat
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import SecretBundleFile, read_secret_file
from filomesa.infrastructure.config.runtime_write import validate_runtime_write_epoch_token
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migrations import public_database_is_empty
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    ActiveRuntimeWriteEpoch,
    RuntimeWriteEpochReadinessStatus,
    evaluate_runtime_write_epoch_readiness,
    read_active_runtime_write_epoch_from_manager,
)

_FILE_MODE = 0o600
_DISALLOWED_PERMISSION_BITS = stat.S_IRWXG | stat.S_IRWXO


class RuntimeEpochRecoveryOutcome(StrEnum):
    """Secret-free result of a recovery attempt that did not fail."""

    NO_RETAINED_EPOCH = "no-retained-epoch"
    ALREADY_MATCHED = "already-matched"
    ADOPTED_LEGACY_TOKEN = "adopted-legacy-token"


class RuntimeEpochRecoveryResult(BaseModel):
    """Secret-free recovery result."""

    model_config = ConfigDict(frozen=True)

    outcome: RuntimeEpochRecoveryOutcome


def _recovery_error(message: str) -> AppException:
    return AppException(ServerErrorCode.CONFIGURATION_ERROR, message=message)


def _read_valid_token(path: Path, *, label: str) -> SecretStr:
    """Read an owner-only token file through the shared token contract without echoing its value."""
    try:
        token = SecretStr(read_secret_file(path))
        return validate_runtime_write_epoch_token(token)
    except AppException, ValidationError, UnicodeError, OSError:
        raise _recovery_error(f"{label} is not a valid owner-only runtime write epoch token file") from None


def _read_legacy_token(legacy_bundle_root: Path) -> SecretStr | None:
    """Read only the token entry of the known legacy bundle; return None when no candidate exists."""
    token_path = legacy_bundle_root / SecretBundleFile.RUNTIME_WRITE_EPOCH.value
    if legacy_bundle_root.is_symlink() or not legacy_bundle_root.is_dir():
        return None
    if legacy_bundle_root.stat().st_mode & _DISALLOWED_PERMISSION_BITS:
        raise _recovery_error("Legacy deployment state directory must be owner-only; it was not used")
    if not token_path.exists() and not token_path.is_symlink():
        return None
    return _read_valid_token(token_path, label="Legacy runtime write epoch token")


def _replace_token_atomically(path: Path, token: SecretStr) -> None:
    staging = path.parent / f".{path.name}.recovery-{secrets.token_hex(8)}"
    descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _FILE_MODE)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(token.get_secret_value())
        staging.replace(path)
    except BaseException:
        staging.unlink(missing_ok=True)
        raise


def recover_runtime_epoch_token(
    *,
    active_epoch: ActiveRuntimeWriteEpoch | None,
    runtime_token_file: Path,
    legacy_bundle_root: Path | None,
) -> RuntimeEpochRecoveryResult:
    """Adopt the legacy token only when it matches the retained database's active epoch.

    The runtime token is replaced only after the candidate's digest matches. Every other
    mismatch raises without changing any file.
    """
    if active_epoch is None:
        return RuntimeEpochRecoveryResult(outcome=RuntimeEpochRecoveryOutcome.NO_RETAINED_EPOCH)

    runtime_token = _read_valid_token(runtime_token_file, label="Runtime write epoch token")
    status = evaluate_runtime_write_epoch_readiness(epoch_token=runtime_token, active_epoch=active_epoch).status
    if status is RuntimeWriteEpochReadinessStatus.MATCH:
        return RuntimeEpochRecoveryResult(outcome=RuntimeEpochRecoveryOutcome.ALREADY_MATCHED)

    candidate = _read_legacy_token(legacy_bundle_root) if legacy_bundle_root is not None else None
    if candidate is None:
        raise _recovery_error(
            "The retained database's active runtime write epoch does not match the runtime state, "
            "and no legacy deployment state with a token was found. The database was not changed. "
            "Restore the deployment state or backup that holds the original token, then rerun bootstrap; "
            "if the token is lost, use the ordered `task db:cutover` workflow."
        )
    candidate_status = evaluate_runtime_write_epoch_readiness(epoch_token=candidate, active_epoch=active_epoch).status
    if candidate_status is not RuntimeWriteEpochReadinessStatus.MATCH:
        raise _recovery_error(
            "The legacy deployment state token does not match the retained database's active runtime "
            "write epoch. Neither the database nor the runtime state was changed. Restore the deployment "
            "state or backup that holds the original token; if the token is lost, use the ordered "
            "`task db:cutover` workflow."
        )
    _replace_token_atomically(runtime_token_file, candidate)
    return RuntimeEpochRecoveryResult(outcome=RuntimeEpochRecoveryOutcome.ADOPTED_LEGACY_TOKEN)


async def read_retained_active_epoch(database_url: str) -> ActiveRuntimeWriteEpoch | None:
    """Read the active epoch of a retained database; return None for an empty database."""
    manager = DatabaseManager(database_url)
    try:
        async with manager.engine.connect() as connection:
            if await connection.run_sync(public_database_is_empty):
                return None
        return await read_active_runtime_write_epoch_from_manager(manager)
    finally:
        await manager.close()


__all__ = [
    "RuntimeEpochRecoveryOutcome",
    "RuntimeEpochRecoveryResult",
    "read_retained_active_epoch",
    "recover_runtime_epoch_token",
]
