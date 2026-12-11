"""Runtime-role database diagnostic probe tests."""

import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database import runtime_diagnostics
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.runtime_diagnostics import (
    probe_runtime_database_connection,
    read_runtime_database_info,
)
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId

_MODULE = "filomesa.infrastructure.database.runtime_diagnostics"


def _session(events: list[str], *, engine_version: str = "16.4") -> AsyncMock:
    session = AsyncMock()
    session.__aenter__.return_value = session

    async def execute(statement: Any) -> MagicMock:
        events.append(str(statement))
        result = MagicMock()
        result.scalar_one.return_value = engine_version
        return result

    session.execute.side_effect = execute
    connection = AsyncMock()
    connection.run_sync.return_value = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head="head_b",
        current_revisions=("head_a",),
    )
    session.connection.return_value = connection
    return session


def _bind_recorder(events: list[str]) -> Callable[..., Any]:
    async def bind(_session: object, role: DatabaseRoleId) -> None:
        events.append(f"bind:{role.value}")

    return bind


@pytest.mark.asyncio
async def test_connection_probe_binds_runtime_role_before_select() -> None:
    events: list[str] = []
    with (
        patch(f"{_MODULE}.AsyncSession", return_value=_session(events)),
        patch(f"{_MODULE}.bind_database_role", new=_bind_recorder(events)),
    ):
        assert await probe_runtime_database_connection(MagicMock()) is True

    assert events == ["bind:runtime", "SELECT 1"]


@pytest.mark.asyncio
async def test_connection_probe_is_false_when_role_binding_fails() -> None:
    events: list[str] = []
    with (
        patch(f"{_MODULE}.AsyncSession", return_value=_session(events)),
        patch(
            f"{_MODULE}.bind_database_role",
            new=AsyncMock(side_effect=AppException(DatabaseErrorCode.QUERY_ERROR, "denied")),
        ),
    ):
        assert await probe_runtime_database_connection(MagicMock()) is False

    assert events == []


@pytest.mark.asyncio
async def test_connection_probe_times_out() -> None:
    session = _session([])

    async def slow(*_args: object) -> None:
        await asyncio.Event().wait()

    with (
        patch(f"{_MODULE}.AsyncSession", return_value=session),
        patch(f"{_MODULE}.bind_database_role", new=slow),
    ):
        assert await probe_runtime_database_connection(MagicMock(), timeout_seconds=0) is False


@pytest.mark.asyncio
async def test_info_reads_version_and_migration_after_runtime_binding() -> None:
    events: list[str] = []
    with (
        patch(f"{_MODULE}.AsyncSession", return_value=_session(events, engine_version="16.4")),
        patch(f"{_MODULE}.bind_database_role", new=_bind_recorder(events)),
    ):
        info = await read_runtime_database_info(MagicMock())

    assert events == ["bind:runtime", "SHOW server_version"]
    assert info is not None
    assert info.engine_version == "16.4"
    assert info.migration.status is MigrationHeadStatus.KNOWN_OLDER
    assert info.migration.expected_head == "head_b"
    assert info.migration.current_revisions == ("head_a",)


@pytest.mark.asyncio
async def test_info_is_none_on_query_failure_and_timeout() -> None:
    with (
        patch(f"{_MODULE}.AsyncSession", return_value=_session([])),
        patch(f"{_MODULE}.bind_database_role", new=AsyncMock(side_effect=RuntimeError("boom"))),
    ):
        assert await read_runtime_database_info(MagicMock()) is None

    async def slow(*_args: object) -> None:
        await asyncio.Event().wait()

    with (
        patch(f"{_MODULE}.AsyncSession", return_value=_session([])),
        patch(f"{_MODULE}.bind_database_role", new=slow),
    ):
        assert await read_runtime_database_info(MagicMock(), timeout_seconds=0) is None


@pytest.mark.asyncio
async def test_info_propagates_alembic_graph_failure_instead_of_unavailable() -> None:
    failure = AppException(DatabaseErrorCode.QUERY_ERROR, "Expected exactly one Alembic head, found 2")
    with (
        patch(f"{_MODULE}.load_migration_revision_contract", side_effect=failure),
        patch(f"{_MODULE}.AsyncSession") as session_factory,
    ):
        with pytest.raises(AppException):
            await read_runtime_database_info(MagicMock())

    session_factory.assert_not_called()


def test_probe_timeout_constant_is_owned_here() -> None:
    assert runtime_diagnostics.DATABASE_PROBE_TIMEOUT_SECONDS == 3
