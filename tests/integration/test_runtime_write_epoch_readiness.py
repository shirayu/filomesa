"""Real PostgreSQL coverage for runtime write epoch readiness."""

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadinessStatus,
    check_runtime_write_epoch_readiness,
)
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    WRONG_TOKEN,
    prepare_epoch_database,
)
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


@pytest.mark.asyncio
async def test_runtime_write_readiness_detects_mismatch_before_protected_write(
    isolated_database_url: str,
) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            write_epoch_id, _ = await prepare_epoch_database(connection)

        matching = await check_runtime_write_epoch_readiness(
            isolated_database_url,
            epoch_token=SecretStr(CURRENT_TOKEN),
        )
        mismatch = await check_runtime_write_epoch_readiness(
            isolated_database_url,
            epoch_token=SecretStr(WRONG_TOKEN),
        )

        assert matching.status is RuntimeWriteEpochReadinessStatus.MATCH
        assert matching.active_epoch_id == write_epoch_id
        assert mismatch.status is RuntimeWriteEpochReadinessStatus.MISMATCH
        assert mismatch.active_epoch_id == write_epoch_id
        assert WRONG_TOKEN not in mismatch.model_dump_json()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_runtime_role_checks_readiness_without_control_table_access(
    isolated_runtime_database_url: str,
) -> None:
    result = await check_runtime_write_epoch_readiness(
        isolated_runtime_database_url,
        epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
    )
    engine = create_async_engine(isolated_runtime_database_url, hide_parameters=True)
    try:
        assert result.status is RuntimeWriteEpochReadinessStatus.MATCH
        async with engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(text("SELECT id FROM runtime_write_epochs"))
    finally:
        await engine.dispose()
