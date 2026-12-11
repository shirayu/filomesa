"""Tests for the model-scoped PostgreSQL coordination adapter."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.database.model_lease_coordination import SqlAlchemyModelLeaseCoordination


@pytest.mark.asyncio
async def test_coordination_lock_sets_timeout_and_uses_canonical_model_key() -> None:
    session = AsyncMock(spec=AsyncSession)
    lock = SqlAlchemyModelLeaseCoordination(session).lock(ModelIdentifier.parse("provider/model"))

    async with lock:
        pass

    assert session.execute.await_count == 2
    timeout_statement, timeout_parameters = session.execute.await_args_list[0].args
    lock_statement, lock_parameters = session.execute.await_args_list[1].args
    assert "set_config('lock_timeout'" in str(timeout_statement)
    assert timeout_parameters == {"timeout": "3000ms"}
    assert "pg_advisory_xact_lock" in str(lock_statement)
    assert lock_parameters == {"model_id": "provider/model"}


@pytest.mark.asyncio
async def test_coordination_lock_reraises_non_timeout_database_error() -> None:
    session = AsyncMock(spec=AsyncSession)
    database_error = DBAPIError(
        statement="SELECT pg_advisory_xact_lock(...)",
        params={},
        orig=RuntimeError("database unavailable"),
        connection_invalidated=False,
    )
    session.execute.side_effect = [None, database_error]
    lock = SqlAlchemyModelLeaseCoordination(session).lock(ModelIdentifier.parse("provider/model"))

    with pytest.raises(DBAPIError) as exc_info:
        async with lock:
            pass

    assert exc_info.value is database_error
