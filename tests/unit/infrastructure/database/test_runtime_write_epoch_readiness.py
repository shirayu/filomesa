"""Runtime write epoch readiness contract tests."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy.engine import Result
from sqlalchemy.exc import SQLAlchemyError

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.runtime_write_contract import runtime_write_epoch_from_token
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    ActiveRuntimeWriteEpoch,
    RuntimeWriteEpochReadinessStatus,
    evaluate_runtime_write_epoch_readiness,
    format_runtime_write_epoch_failure,
    read_active_runtime_write_epoch_from_connection,
)
from tests.factories import make_validated_async_connection


def _empty_readiness_result() -> Result[Any]:
    mappings = Mock()
    mappings.one_or_none.return_value = None
    result = Mock(spec=Result)
    result.mappings.return_value = mappings
    return result


_TOKEN = "readiness-runtime-write-token-000000000000000000"
_OTHER_TOKEN = "other-readiness-runtime-write-token-00000000000000"


def _epoch(token: str = _TOKEN) -> ActiveRuntimeWriteEpoch:
    material = runtime_write_epoch_from_token(
        token=SecretStr(token),
        release_identity="release-a",
        release_generation=3,
    )
    return ActiveRuntimeWriteEpoch(
        write_epoch_id=uuid.UUID("00000000-0000-0000-0000-000000000123"),
        token_digest=material.token_digest,
        release_identity=material.release_identity,
        release_generation=material.release_generation,
    )


def test_readiness_reports_missing_without_secret_material() -> None:
    result = evaluate_runtime_write_epoch_readiness(epoch_token=SecretStr(_TOKEN), active_epoch=None)

    assert result.status is RuntimeWriteEpochReadinessStatus.MISSING
    assert result.active_epoch_id is None
    assert result.release_identity is None
    assert result.release_generation is None
    assert _TOKEN not in result.model_dump_json()


def test_readiness_reports_match_with_active_identity_only() -> None:
    result = evaluate_runtime_write_epoch_readiness(epoch_token=SecretStr(_TOKEN), active_epoch=_epoch())

    assert result.status is RuntimeWriteEpochReadinessStatus.MATCH
    assert result.active_epoch_id == uuid.UUID("00000000-0000-0000-0000-000000000123")
    assert result.release_identity == "release-a"
    assert result.release_generation == 3
    assert _TOKEN not in result.model_dump_json()


def test_readiness_reports_mismatch_without_digest_or_raw_token() -> None:
    active_epoch = _epoch(_OTHER_TOKEN)
    result = evaluate_runtime_write_epoch_readiness(epoch_token=SecretStr(_TOKEN), active_epoch=active_epoch)
    serialized = result.model_dump_json()

    assert result.status is RuntimeWriteEpochReadinessStatus.MISMATCH
    assert result.active_epoch_id == uuid.UUID("00000000-0000-0000-0000-000000000123")
    assert _TOKEN not in serialized
    assert _OTHER_TOKEN not in serialized
    assert active_epoch.token_digest not in serialized


def test_failure_message_includes_remediation_without_secret_or_digest() -> None:
    active_epoch = _epoch(_OTHER_TOKEN)
    result = evaluate_runtime_write_epoch_readiness(epoch_token=SecretStr(_TOKEN), active_epoch=active_epoch)
    message = format_runtime_write_epoch_failure(result)

    assert "status=mismatch" in message
    assert "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN" in message
    assert "`task db:check:runtime-write`" in message
    assert "`task db:cutover`" in message
    assert "restore the deployment state or backup" in message.lower()
    assert "recreate" not in message.lower()
    assert _TOKEN not in message
    assert _OTHER_TOKEN not in message
    assert active_epoch.token_digest not in message


@pytest.mark.asyncio
async def test_readiness_read_failure_is_secret_free_unavailable_error() -> None:
    class FailingConnection:
        def __init__(self) -> None:
            pass

        async def execute(self, statement: object) -> object:
            del statement
            raise SQLAlchemyError("postgresql+asyncpg://user:secret@db/app")

    with pytest.raises(AppException) as exc_info:
        await read_active_runtime_write_epoch_from_connection(make_validated_async_connection(FailingConnection()))

    message = str(exc_info.value)
    assert exc_info.value.error_code is DatabaseErrorCode.QUERY_ERROR
    assert "current database artifacts" in message
    assert "`task db:setup:database`" in message
    assert "`task db:check:runtime-write`" in message
    assert "secret" not in message


@pytest.mark.asyncio
async def test_readiness_reader_returns_none_when_database_has_no_active_epoch() -> None:
    class EmptyConnection:
        def __init__(self) -> None:
            pass

        async def execute(self, statement: object) -> Result[Any]:
            assert "current_runtime_write_epoch_readiness" in str(statement)
            return _empty_readiness_result()

    assert (
        await read_active_runtime_write_epoch_from_connection(make_validated_async_connection(EmptyConnection()))
        is None
    )
