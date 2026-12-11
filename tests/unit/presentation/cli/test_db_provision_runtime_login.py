"""Tests for the runtime database login provisioning CLI command."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import (
    RuntimeDatabaseCredential,
    SecretBundleScope,
    ensure_secret_bundle,
)
from filomesa.infrastructure.database import capability_role_provisioning
from filomesa.infrastructure.database.capability_role_provisioning import (
    create_capability_login,
    provision_capability_roles,
)
from filomesa.infrastructure.database.runtime_database_permissions import (
    RuntimeDatabasePermissionIssue,
    RuntimeDatabasePermissionReport,
)
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId
from filomesa.presentation.cli.db import provision_runtime_login as command_module
from filomesa.presentation.cli.db.provision_runtime_login import ProvisionRuntimeLoginCommand


@pytest.fixture
def permission_readback(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    target_urls: list[str] = []

    async def fake_verify_runtime_database_permissions(
        runtime_url: str,
        *,
        login: str,
        password: str,
    ) -> None:
        del password
        target_urls.append(f"{runtime_url}|{login}")

    monkeypatch.setattr(
        capability_role_provisioning,
        "_verify_runtime_database_permissions",
        fake_verify_runtime_database_permissions,
    )
    return target_urls


def test_provision_runtime_login_command_reads_files_and_does_not_print_credentials(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def fake_provision_runtime_login(
        provisioning_url: str,
        *,
        credential: RuntimeDatabaseCredential,
    ) -> object:
        assert provisioning_url == "postgresql+asyncpg://owner:secret@db:5432/filomesa"
        assert credential.login == "filomesa_runtime_app"
        assert credential.password == SecretStr("runtime-secret")
        return type("Result", (), {"login": credential.login})()

    provisioning_url_file = tmp_path / "provisioning-url"
    provisioning_url_file.write_text("postgresql+asyncpg://owner:secret@db:5432/filomesa", encoding="utf-8")
    provisioning_url_file.chmod(0o600)
    secret_bundle = tmp_path / "secrets"
    values = iter(f"runtime-secret-{index}" for index in range(20))
    ensure_secret_bundle(secret_bundle, SecretBundleScope.PROVISIONING, generator=lambda: next(values))
    (secret_bundle / "runtime-database-password").write_text("runtime-secret", encoding="utf-8")
    (secret_bundle / "runtime-database-password").chmod(0o600)
    console = MagicMock()
    monkeypatch.setattr(
        "filomesa.infrastructure.database.capability_role_provisioning.provision_runtime_login",
        fake_provision_runtime_login,
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ProvisionRuntimeLoginCommand().handle(
        Namespace(
            provisioning_url_file=provisioning_url_file,
            secret_bundle=secret_bundle,
        )
    )

    assert result is True
    console.print_success.assert_called_once()
    console.print_plain.assert_not_called()


@pytest.mark.asyncio
async def test_runtime_permission_readback_rejects_target_database_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeDatabaseManager:
        def __init__(self, database_url: str) -> None:
            self.database_url = database_url
            self.closed = False

        async def close(self) -> None:
            self.closed = True

    manager: FakeDatabaseManager | None = None

    def fake_manager(database_url: str) -> FakeDatabaseManager:
        nonlocal manager
        manager = FakeDatabaseManager(database_url)
        return manager

    async def fake_check(active_manager: FakeDatabaseManager) -> RuntimeDatabasePermissionReport:
        assert active_manager is manager
        return RuntimeDatabasePermissionReport(
            issues=(RuntimeDatabasePermissionIssue(object_name="messages", missing_privileges=("INSERT",)),)
        )

    monkeypatch.setattr(capability_role_provisioning, "DatabaseManager", fake_manager)
    monkeypatch.setattr(
        capability_role_provisioning,
        "check_runtime_database_permissions_for_manager",
        fake_check,
    )

    with pytest.raises(AppException, match="unsafe runtime database permissions"):
        await capability_role_provisioning._verify_runtime_database_permissions(
            "postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="filomesa_runtime_app",
            password="runtime-secret",
        )

    assert manager is not None
    assert manager.database_url == "postgresql+asyncpg://filomesa_runtime_app:runtime-secret@db:5432/filomesa"
    assert manager.closed


class FakeAsyncpgConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.closed = False

    async def execute(self, statement: str, *arguments: str) -> None:
        del arguments
        self.statements.append(statement)

    async def close(self) -> None:
        self.closed = True

    async def fetchrow(self, statement: str, login: str) -> dict[str, bool] | None:
        del statement, login
        return None


class ReadbackAsyncpgConnection(FakeAsyncpgConnection):
    def __init__(self, *, password_accepts: bool = True, unsafe: bool = False) -> None:
        super().__init__()
        self.password_accepts = password_accepts
        self.unsafe = unsafe
        self.fetchrow_calls = 0

    async def fetchrow(self, statement: str, login: str) -> dict[str, bool] | None:
        del login
        self.fetchrow_calls += 1
        if self.fetchrow_calls <= 2:
            return {
                "rolcanlogin": True,
                "rolsuper": self.unsafe,
                "rolcreatedb": False,
                "rolcreaterole": False,
                "rolinherit": True,
                "rolreplication": False,
                "rolbypassrls": False,
            }
        assert "runtime_member" in statement
        return {"runtime_member": True, "operator_member": False}

    async def fetchval(self, statement: str) -> str:
        del statement
        if not self.password_accepts:
            raise RuntimeError("password rejected")
        return "runtime_login"


class FreshReadbackAsyncpgConnection(FakeAsyncpgConnection):
    def __init__(self) -> None:
        super().__init__()
        self.fetchrow_calls = 0

    async def fetchrow(self, statement: str, login: str) -> dict[str, bool] | None:
        del login
        self.fetchrow_calls += 1
        if self.fetchrow_calls == 1:
            return None
        if self.fetchrow_calls == 2:
            return {
                "rolcanlogin": True,
                "rolsuper": False,
                "rolcreatedb": False,
                "rolcreaterole": False,
                "rolinherit": True,
                "rolreplication": False,
                "rolbypassrls": False,
            }
        assert "runtime_member" in statement
        return {"runtime_member": True, "operator_member": False}


@pytest.mark.asyncio
async def test_capability_role_provisioning_executes_locked_role_normalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = FakeAsyncpgConnection()
    connected_urls: list[str] = []

    async def fake_connect(url: str) -> FakeAsyncpgConnection:
        connected_urls.append(url)
        return connection

    monkeypatch.setattr(capability_role_provisioning.asyncpg, "connect", fake_connect)

    await provision_capability_roles("postgresql+asyncpg://owner:secret@db:5432/postgres")

    assert connected_urls == ["postgresql://owner:secret@db:5432/postgres"]
    assert "pg_advisory_lock" in connection.statements[0]
    assert any("ALTER ROLE filomesa_runtime" in statement for statement in connection.statements)
    assert any("REVOKE filomesa_runtime FROM filomesa_operator" in statement for statement in connection.statements)
    assert "pg_advisory_unlock" in connection.statements[-1]
    assert connection.closed


@pytest.mark.asyncio
async def test_create_capability_login_quotes_login_password_and_closes_connection(
    monkeypatch: pytest.MonkeyPatch,
    permission_readback: list[str],
) -> None:
    admin_connection = FreshReadbackAsyncpgConnection()
    password_connection = ReadbackAsyncpgConnection()
    connections = iter((admin_connection, password_connection))

    async def fake_connect(url: str) -> FakeAsyncpgConnection:
        if len(admin_connection.statements) == 0:
            assert url == "postgresql://owner:secret@db:5432/postgres"
        else:
            assert url == "postgresql://runtime%22login:pass%27word@db:5432/filomesa"
        return next(connections)

    monkeypatch.setattr(capability_role_provisioning.asyncpg, "connect", fake_connect)

    await create_capability_login(
        "postgresql+asyncpg://owner:secret@db:5432/postgres",
        runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
        login='runtime"login',
        password="pass'word",
        database_role=DatabaseRoleId.RUNTIME,
    )

    assert '"runtime""login"' in admin_connection.statements[1]
    assert "PASSWORD 'pass''word'" in admin_connection.statements[1]
    assert 'GRANT "filomesa_runtime" TO "runtime""login"' in admin_connection.statements[2]
    assert admin_connection.closed
    assert password_connection.closed
    assert permission_readback == [
        'postgresql+asyncpg://owner:secret@db:5432/filomesa|runtime"login',
    ]


@pytest.mark.asyncio
async def test_create_capability_login_reuses_matching_retained_login_without_resetting_password(
    monkeypatch: pytest.MonkeyPatch,
    permission_readback: list[str],
) -> None:
    admin_connection = ReadbackAsyncpgConnection()

    async def fake_connect(url: str) -> ReadbackAsyncpgConnection:
        del url
        return admin_connection

    monkeypatch.setattr(capability_role_provisioning.asyncpg, "connect", fake_connect)

    await create_capability_login(
        "postgresql+asyncpg://owner:secret@db:5432/postgres",
        runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
        login="runtime_login",
        password="retained-password",
        database_role=DatabaseRoleId.RUNTIME,
    )

    assert not any("CREATE ROLE" in statement or "ALTER ROLE" in statement for statement in admin_connection.statements)
    assert admin_connection.closed
    assert permission_readback == [
        "postgresql+asyncpg://owner:secret@db:5432/filomesa|runtime_login",
    ]


@pytest.mark.asyncio
async def test_create_capability_login_rejects_retained_password_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    permission_readback: list[str],
) -> None:
    admin_connection = ReadbackAsyncpgConnection()
    password_connection = ReadbackAsyncpgConnection(password_accepts=False)
    connections = iter((admin_connection, password_connection))

    async def fake_connect(url: str) -> ReadbackAsyncpgConnection:
        del url
        return next(connections)

    monkeypatch.setattr(capability_role_provisioning.asyncpg, "connect", fake_connect)

    with pytest.raises(AppException, match="password readback failed"):
        await create_capability_login(
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="wrong-password",
            database_role=DatabaseRoleId.RUNTIME,
        )

    assert admin_connection.closed
    assert password_connection.closed
    assert permission_readback == []


@pytest.mark.asyncio
async def test_create_capability_login_rejects_privileged_retained_login(
    monkeypatch: pytest.MonkeyPatch,
    permission_readback: list[str],
) -> None:
    connection = ReadbackAsyncpgConnection(unsafe=True)

    async def fake_connect(url: str) -> ReadbackAsyncpgConnection:
        del url
        return connection

    monkeypatch.setattr(capability_role_provisioning.asyncpg, "connect", fake_connect)

    with pytest.raises(AppException, match="unsafe role attributes"):
        await create_capability_login(
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            runtime_url="postgresql+asyncpg://owner:secret@db:5432/filomesa",
            login="runtime_login",
            password="retained-password",
            database_role=DatabaseRoleId.RUNTIME,
        )
    assert permission_readback == []
