"""Tests for capability-login readback failure contracts."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database import capability_role_provisioning as provisioning
from filomesa.infrastructure.database.runtime_database_permissions import RuntimeDatabasePermissionReport
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId


class SequenceReadbackConnection:
    def __init__(self, rows: list[dict[str, bool] | None | list[object]]) -> None:
        self.rows = rows
        self.closed = False

    async def execute(self, statement: str, *arguments: str) -> None:
        del statement, arguments

    async def close(self) -> None:
        self.closed = True

    async def fetchrow(self, statement: str, login: str) -> dict[str, bool] | None | list[object]:
        del statement, login
        return self.rows.pop(0)


class NoFetchrowConnection:
    def __init__(self) -> None:
        self.closed = False

    async def execute(self, statement: str, *arguments: str) -> None:
        del statement, arguments

    async def close(self) -> None:
        self.closed = True


def _safe_role_row() -> dict[str, bool]:
    return {
        "rolcanlogin": True,
        "rolsuper": False,
        "rolcreatedb": False,
        "rolcreaterole": False,
        "rolinherit": True,
        "rolreplication": False,
        "rolbypassrls": False,
    }


@pytest.mark.asyncio
async def test_create_capability_login_rejects_connection_without_metadata_readback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = NoFetchrowConnection()

    async def fake_connect(url: str) -> NoFetchrowConnection:
        del url
        return connection

    monkeypatch.setattr(provisioning.asyncpg, "connect", fake_connect)

    with pytest.raises(AppException, match="cannot be verified"):
        await provisioning.create_capability_login(
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="retained-password",
            database_role=DatabaseRoleId.RUNTIME,
        )

    assert connection.closed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([None, None], "was not created"),
        ([_safe_role_row(), _safe_role_row(), None], "no capability membership"),
        (
            [_safe_role_row(), _safe_role_row(), {"runtime_member": False, "operator_member": False}],
            "unsafe capability membership",
        ),
    ],
)
async def test_create_capability_login_rejects_incomplete_readback(
    monkeypatch: pytest.MonkeyPatch,
    rows: list[dict[str, bool] | None | list[object]],
    message: str,
) -> None:
    connection = SequenceReadbackConnection(rows)

    async def fake_connect(url: str) -> SequenceReadbackConnection:
        del url
        return connection

    monkeypatch.setattr(provisioning.asyncpg, "connect", fake_connect)

    with pytest.raises(AppException, match=message):
        await provisioning.create_capability_login(
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="retained-password",
            database_role=DatabaseRoleId.RUNTIME,
        )

    assert connection.closed


@pytest.mark.asyncio
async def test_create_capability_login_rejects_invalid_metadata_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = SequenceReadbackConnection([["not-a-row"]])

    async def fake_connect(url: str) -> SequenceReadbackConnection:
        del url
        return connection

    monkeypatch.setattr(provisioning.asyncpg, "connect", fake_connect)

    with pytest.raises(AppException, match="invalid row"):
        await provisioning.create_capability_login(
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="retained-password",
            database_role=DatabaseRoleId.RUNTIME,
        )

    assert connection.closed


@pytest.mark.asyncio
async def test_runtime_permission_readback_maps_checker_failure_and_closes_manager(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeDatabaseManager:
        closed = False

        def __init__(self, database_url: str) -> None:
            self.database_url = database_url

        async def close(self) -> None:
            self.closed = True

    manager: FakeDatabaseManager | None = None

    def fake_manager(database_url: str) -> FakeDatabaseManager:
        nonlocal manager
        manager = FakeDatabaseManager(database_url)
        return manager

    async def fail_check(_manager: FakeDatabaseManager) -> RuntimeDatabasePermissionReport:
        raise RuntimeError("permission query failed")

    monkeypatch.setattr(provisioning, "DatabaseManager", fake_manager)
    monkeypatch.setattr(provisioning, "check_runtime_database_permissions_for_manager", fail_check)

    with pytest.raises(AppException, match="permission readback failed"):
        await provisioning._verify_runtime_database_permissions(
            "postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="runtime-secret",
        )

    assert manager is not None
    assert manager.closed


@pytest.mark.asyncio
async def test_login_password_readback_maps_connection_failure_without_closing_missing_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_connect(_url: str) -> object:
        raise RuntimeError("connection failed")

    monkeypatch.setattr(provisioning.asyncpg, "connect", fail_connect)

    with pytest.raises(AppException, match="password readback failed"):
        await provisioning._verify_login_password(
            "postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="runtime-secret",
        )


@pytest.mark.asyncio
async def test_login_password_readback_can_skip_runtime_permission_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Connection:
        closed = False

        async def fetchval(self, _query: str) -> str:
            return "runtime_login"

        async def close(self) -> None:
            self.closed = True

    connection = Connection()

    async def fake_connect(_url: str) -> Connection:
        return connection

    monkeypatch.setattr(provisioning.asyncpg, "connect", fake_connect)

    await provisioning._verify_login_password(
        "postgresql+asyncpg://owner:secret@db:5432/filomesa",
        login="runtime_login",
        password="runtime-secret",
        verify_runtime_permissions=False,
    )

    assert connection.closed
