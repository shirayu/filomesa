"""Tests for shared PostgreSQL test-role provisioning adapters."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tests import database_role_provisioning
from tests.subprocess_e2e import server_process


@pytest.mark.asyncio
async def test_test_role_adapter_delegates_to_production_provisioner(monkeypatch: pytest.MonkeyPatch) -> None:
    provisioner = AsyncMock()
    monkeypatch.setattr(database_role_provisioning, "_provision_capability_roles", provisioner)

    admin_url = "postgresql+asyncpg://owner:secret@localhost:25432/postgres"
    await database_role_provisioning.provision_test_capability_roles(admin_url)

    provisioner.assert_awaited_once_with(admin_url)


@pytest.mark.asyncio
async def test_subprocess_role_adapter_delegates_to_production_provisioner(monkeypatch: pytest.MonkeyPatch) -> None:
    provisioner = AsyncMock()
    monkeypatch.setattr(server_process, "_provision_capability_roles", provisioner)

    base_url = "postgresql+asyncpg://owner:secret@localhost:25432/filomesa"
    await server_process.provision_capability_roles(base_url)

    provisioner.assert_awaited_once_with("postgresql://owner:secret@localhost:25432/postgres")


def test_subprocess_server_uses_test_storage_overrides_without_leaking_them(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        server_process,
        "_PRISTINE_ENVIRON",
        {
            "FILOMESA_STORAGE_TEST_ENDPOINT_URL": "http://localhost:29000",
            "FILOMESA_STORAGE_TEST_ACCESS_KEY_ID": "test-access-key",
            "FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY": "test-secret-key",
        },
    )

    env = server_process.base_subprocess_env(database_url="postgresql+asyncpg://user:pass@localhost/test", port=41000)

    assert env["FILOMESA_STORAGE__ENDPOINT_URL"] == "http://localhost:29000"
    assert env["FILOMESA_STORAGE__ACCESS_KEY_ID"] == "test-access-key"
    assert env["FILOMESA_STORAGE__SECRET_ACCESS_KEY"] == "test-secret-key"
    assert not any(name.startswith("FILOMESA_STORAGE_TEST_") for name in env)
