"""Runtime write epoch readiness checks."""

from __future__ import annotations

import hashlib
import secrets
from enum import StrEnum
from typing import cast

from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, WriteEpochId
from filomesa.domain.value_objects.runtime_cutover_identifiers import ReleaseGeneration
from filomesa.infrastructure.database.connection import DatabaseManager

RUNTIME_WRITE_EPOCH_TOKEN_ENV_VAR = "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN"


class RuntimeWriteEpochReadinessStatus(StrEnum):
    """Secret-free active runtime write epoch readiness state."""

    MATCH = "match"
    MISSING = "missing"
    MISMATCH = "mismatch"


class ActiveRuntimeWriteEpoch(BaseModel):
    """Non-secret active epoch identity plus stored digest for local comparison."""

    model_config = ConfigDict(frozen=True)

    write_epoch_id: WriteEpochId
    token_digest: EpochTokenDigest
    release_identity: str
    release_generation: ReleaseGeneration


class RuntimeWriteEpochReadiness(BaseModel):
    """Secret-free readiness result for operator surfaces."""

    model_config = ConfigDict(frozen=True)

    status: RuntimeWriteEpochReadinessStatus
    active_epoch_id: WriteEpochId | None
    release_identity: str | None
    release_generation: ReleaseGeneration | None


def format_runtime_write_epoch_readiness(result: RuntimeWriteEpochReadiness) -> str:
    """Return a secret-free readiness summary for startup and operator surfaces."""
    return (
        f"status={result.status.value}\n"
        f"active_epoch_id={result.active_epoch_id}\n"
        f"release_identity={result.release_identity}\n"
        f"release_generation={result.release_generation}"
    )


def format_runtime_write_epoch_failure(result: RuntimeWriteEpochReadiness) -> str:
    """Return a secret-free failure message with operator remediation."""
    summary = format_runtime_write_epoch_readiness(result)
    if result.status is RuntimeWriteEpochReadinessStatus.MISSING:
        remediation = (
            f"{RUNTIME_WRITE_EPOCH_TOKEN_ENV_VAR} must be provisioned as the active database epoch. "
            "For a disposable development volume, rerun `task db:setup:database` with the intended deployment token. "
            "For production, use the ordered `task db:cutover` workflow. "
            "Then run `task db:check:runtime-write` to confirm readiness."
        )
        return f"No active runtime write epoch exists.\n{summary}\n{remediation}"
    remediation = (
        f"{RUNTIME_WRITE_EPOCH_TOKEN_ENV_VAR} must match the active database epoch. "
        "The database data was not changed. "
        "First restore the deployment state or backup that holds the original token and rerun bootstrap. "
        "If the token is lost, use the ordered `task db:cutover` workflow. "
        "Then run `task db:check:runtime-write` to confirm readiness."
    )
    return f"Configured runtime write epoch token does not match the active database epoch.\n{summary}\n{remediation}"


def format_runtime_write_epoch_unavailable_failure() -> str:
    """Return secret-free remediation when the readiness function is unavailable."""
    return (
        "Runtime write epoch readiness could not read the active database epoch. "
        "For a disposable development volume, recreate the volume and rerun `task db:setup:database` with the intended "
        "deployment token. For an existing database, restore the current database artifacts with the "
        "provisioning owner. Then rerun `task db:check:runtime-write`. "
        "Verify the runtime database login can execute the readiness function but still cannot read "
        "runtime_write_epochs directly."
    )


def evaluate_runtime_write_epoch_readiness(
    *,
    epoch_token: SecretStr,
    active_epoch: ActiveRuntimeWriteEpoch | None,
) -> RuntimeWriteEpochReadiness:
    """Compare the deployment epoch token with the active DB epoch without exposing secrets."""
    if active_epoch is None:
        return RuntimeWriteEpochReadiness(
            status=RuntimeWriteEpochReadinessStatus.MISSING,
            active_epoch_id=None,
            release_identity=None,
            release_generation=None,
        )

    raw_token = epoch_token.get_secret_value()
    expected_digest = hashlib.sha256(raw_token.encode("ascii")).hexdigest()
    status = (
        RuntimeWriteEpochReadinessStatus.MATCH
        if secrets.compare_digest(active_epoch.token_digest, expected_digest)
        else RuntimeWriteEpochReadinessStatus.MISMATCH
    )
    return RuntimeWriteEpochReadiness(
        status=status,
        active_epoch_id=active_epoch.write_epoch_id,
        release_identity=active_epoch.release_identity,
        release_generation=active_epoch.release_generation,
    )


async def read_active_runtime_write_epoch_from_connection(
    connection: AsyncConnection,
) -> ActiveRuntimeWriteEpoch | None:
    """Read active epoch readiness through the runtime-role safe database function."""
    try:
        row = (
            (
                # lint: raw-sql-exempt - PostgreSQL readiness function reads protected epoch and release fields.
                await connection.execute(
                    text(
                        """
                        SELECT id, token_digest, release_identity, release_generation
                        FROM current_runtime_write_epoch_readiness()
                        """
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
    except SQLAlchemyError:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            format_runtime_write_epoch_unavailable_failure(),
        ) from None

    if row is None:
        return None
    return ActiveRuntimeWriteEpoch(
        write_epoch_id=cast(WriteEpochId, row["id"]),
        token_digest=cast(EpochTokenDigest, row["token_digest"]),
        release_identity=cast(str, row["release_identity"]),
        release_generation=cast(ReleaseGeneration, row["release_generation"]),
    )


async def read_active_runtime_write_epoch(database_url: str) -> ActiveRuntimeWriteEpoch | None:
    """Read the active runtime write epoch using the caller's database URL."""
    db_manager = DatabaseManager(database_url)
    try:
        return await read_active_runtime_write_epoch_from_manager(db_manager)
    finally:
        await db_manager.close()


async def read_active_runtime_write_epoch_from_manager(
    db_manager: DatabaseManager,
) -> ActiveRuntimeWriteEpoch | None:
    """Read the active runtime write epoch using an existing database manager."""
    async with db_manager.engine.connect() as connection:
        return await read_active_runtime_write_epoch_from_connection(connection)


async def check_runtime_write_epoch_readiness(
    database_url: str,
    *,
    epoch_token: SecretStr,
) -> RuntimeWriteEpochReadiness:
    """Return secret-free readiness by comparing environment token to active DB epoch."""
    return evaluate_runtime_write_epoch_readiness(
        epoch_token=epoch_token,
        active_epoch=await read_active_runtime_write_epoch(database_url),
    )


async def check_runtime_write_epoch_readiness_for_manager(
    db_manager: DatabaseManager,
    *,
    epoch_token: SecretStr,
) -> RuntimeWriteEpochReadiness:
    """Return readiness using the server-owned runtime database manager."""
    return evaluate_runtime_write_epoch_readiness(
        epoch_token=epoch_token,
        active_epoch=await read_active_runtime_write_epoch_from_manager(db_manager),
    )
