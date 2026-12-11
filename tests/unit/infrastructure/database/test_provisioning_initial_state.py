from __future__ import annotations

from collections.abc import Callable
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr
from sqlalchemy import Connection

from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.infrastructure.database.provisioning_backends import PostgreSQLProvisioningBackend


@pytest.mark.asyncio
async def test_initial_installation_seed_uses_pending_singleton_and_database_timestamp() -> None:
    db_manager = MagicMock()
    connection = AsyncMock()
    sync_connection = MagicMock(spec=Connection)

    async def run_sync(operation: Callable[[Connection], None]) -> None:
        operation(sync_connection)

    connection.run_sync = AsyncMock(side_effect=run_sync)
    connection.execute = AsyncMock()
    transaction = AsyncMock()
    transaction.__aenter__ = AsyncMock(return_value=connection)
    transaction.__aexit__ = AsyncMock(return_value=None)
    db_manager.engine.begin.return_value = transaction
    settings = MagicMock()
    settings.runtime_write.epoch_token = SecretStr("unit-test-runtime-write-token-000000000000000000")
    backend = PostgreSQLProvisioningBackend(db_manager, settings)
    epoch = object()

    with (
        patch(
            "filomesa.infrastructure.database.provisioning_backends.runtime_write_epoch_from_token",
            return_value=epoch,
        ),
        patch("filomesa.infrastructure.database.provisioning_backends.activate_runtime_write_epoch") as activate,
    ):
        await backend._seed_initial_installation_state()

    activate.assert_called_once_with(sync_connection, epoch=epoch, expected_active_epoch_id=None)
    connection.execute.assert_awaited_once()
    execute_args = connection.execute.await_args.args
    statement = execute_args[0]
    assert len(execute_args) in {1, 2}
    compiled = statement.compile()
    parameters: dict[str, object] = dict(compiled.params)
    if len(execute_args) == 2:
        assert execute_args[1] == {"status": InstallationStatus.PENDING.value}
        parameters["status"] = InstallationStatus.PENDING.value

    rendered_sql = compiled.string
    for name, value in parameters.items():
        if value is None:
            rendered_value = "NULL"
        elif isinstance(value, str):
            rendered_value = "'" + value.replace("'", "''") + "'"
        else:
            rendered_value = str(value)
        rendered_sql = rendered_sql.replace(f":{name}", rendered_value)
    normalized_sql = " ".join(rendered_sql.split()).lower()

    assert normalized_sql == (
        "insert into installation_state (id, status, completed_at, created_at) values (1, 'pending', null, now())"
    )
