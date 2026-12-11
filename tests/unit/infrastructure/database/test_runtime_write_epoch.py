"""Runtime write epoch repository lookup tests."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Result

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.repositories.runtime_write_epoch import get_active_write_epoch_id
from tests.factories import make_validated_async_session


def _result_with_scalar_one_or_none(value: object) -> Result[Any]:
    result = Mock(spec=Result)
    result.scalar_one_or_none.return_value = value
    return result


@pytest.mark.asyncio
async def test_active_write_epoch_lookup_rejects_missing_database_epoch() -> None:
    class EmptySession:
        def __init__(self) -> None:
            pass

        async def execute(self, statement: object) -> Result[Any]:
            assert "current_runtime_write_epoch_id" in str(statement)
            return _result_with_scalar_one_or_none(None)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of an epoch lookup")

    with pytest.raises(AppException) as exc_info:
        await get_active_write_epoch_id(make_validated_async_session(EmptySession()))

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert "No active runtime write epoch" in str(exc_info.value)


@pytest.mark.asyncio
async def test_active_write_epoch_lookup_returns_database_epoch_id() -> None:
    write_epoch_id = uuid.UUID("00000000-0000-0000-0000-000000000321")

    class EpochSession:
        def __init__(self) -> None:
            pass

        async def execute(self, statement: object) -> Result[Any]:
            assert "current_runtime_write_epoch_id" in str(statement)
            return _result_with_scalar_one_or_none(write_epoch_id)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of an epoch lookup")

    assert await get_active_write_epoch_id(make_validated_async_session(EpochSession())) == write_epoch_id
