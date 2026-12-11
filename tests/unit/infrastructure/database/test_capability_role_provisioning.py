"""Tests for database capability login provisioning helpers."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from filomesa.infrastructure.bootstrap.secret_bundle import RuntimeDatabaseCredential
from filomesa.infrastructure.database import capability_role_provisioning as provisioning
from filomesa.infrastructure.database.runtime_write_contract import DatabaseRoleId


def test_admin_database_url_targets_postgres_catalog() -> None:
    url = provisioning.admin_database_url("postgresql+asyncpg://owner:secret@db:5432/filomesa")

    assert url == "postgresql+asyncpg://owner:secret@db:5432/postgres"


def test_asyncpg_url_strips_sqlalchemy_driver_without_hiding_password() -> None:
    assert (
        provisioning.asyncpg_url("postgresql+asyncpg://owner:secret@db:5432/filomesa")
        == "postgresql://owner:secret@db:5432/filomesa"
    )


@pytest.mark.asyncio
async def test_provision_runtime_login_creates_runtime_only_login(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, ...]] = []

    async def fake_provision_capability_roles(admin_url: str) -> None:
        calls.append(("roles", admin_url))

    async def fake_create_capability_login(
        admin_url: str,
        *,
        runtime_url: str,
        login: str,
        password: str,
        database_role: DatabaseRoleId,
    ) -> None:
        calls.append(("login", admin_url, runtime_url, login, password, database_role))

    monkeypatch.setattr(provisioning, "provision_capability_roles", fake_provision_capability_roles)
    monkeypatch.setattr(provisioning, "create_capability_login", fake_create_capability_login)

    result = await provisioning.provision_runtime_login(
        "postgresql+asyncpg://owner:secret@db:5432/filomesa",
        credential=RuntimeDatabaseCredential(login="filomesa_runtime_app", password=SecretStr("runtime-secret")),
    )

    assert result.login == "filomesa_runtime_app"
    assert calls == [
        ("roles", "postgresql+asyncpg://owner:secret@db:5432/postgres"),
        (
            "login",
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            "postgresql+asyncpg://owner:secret@db:5432/filomesa",
            "filomesa_runtime_app",
            "runtime-secret",
            DatabaseRoleId.RUNTIME,
        ),
    ]


@pytest.mark.asyncio
async def test_provision_operator_login_uses_operator_role_without_runtime_permission_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, ...]] = []

    async def fake_provision_capability_roles(admin_url: str) -> None:
        calls.append(("roles", admin_url))

    async def fake_create_capability_login(
        admin_url: str,
        *,
        runtime_url: str,
        login: str,
        password: str,
        database_role: DatabaseRoleId,
        verify_runtime_permissions: bool,
    ) -> None:
        calls.append(("login", admin_url, runtime_url, login, password, database_role, verify_runtime_permissions))

    monkeypatch.setattr(provisioning, "provision_capability_roles", fake_provision_capability_roles)
    monkeypatch.setattr(provisioning, "create_capability_login", fake_create_capability_login)

    result = await provisioning.provision_operator_login(
        "postgresql+asyncpg://owner:secret@db:5432/filomesa",
        credential=RuntimeDatabaseCredential(login="filomesa_operator_app", password=SecretStr("operator-secret")),
    )

    assert result.login == "filomesa_operator_app"
    assert calls == [
        ("roles", "postgresql+asyncpg://owner:secret@db:5432/postgres"),
        (
            "login",
            "postgresql+asyncpg://owner:secret@db:5432/postgres",
            "postgresql+asyncpg://owner:secret@db:5432/filomesa",
            "filomesa_operator_app",
            "operator-secret",
            DatabaseRoleId.OPERATOR,
            False,
        ),
    ]
