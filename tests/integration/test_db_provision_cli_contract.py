"""CLI contract coverage for the adminless `db provision` command."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.engine import make_url

from filomesa.infrastructure.bootstrap.secret_bundle import RuntimeDatabaseCredential
from filomesa.infrastructure.database import capability_role_provisioning
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migrations import load_migration_revision_contract
from filomesa.presentation.cli.db.provision import ProvisionCommand
from filomesa.presentation.constants import EnvVar
from tests.database_role_provisioning import drop_database_login
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


@pytest.mark.asyncio
async def test_provision_command_leaves_a_pending_current_head_database_without_an_admin(
    uninitialized_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real `ProvisionCommand.handle()` production caller must stamp the current head."""
    monkeypatch.setenv(EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value, TEST_RUNTIME_WRITE_TOKEN)

    args = argparse.Namespace(
        database_url=uninitialized_database_url,
        llm_provider_base_url="http://localhost:8000/v1",
        llm_provider_model_management_url="http://localhost:8000",
    )

    # `handle()` owns its own event loop via `asyncio.run()`, so it must run off-thread
    # to avoid nesting inside this test's running loop.
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(ProvisionCommand().handle, args).result()
    assert result is True

    db_manager = DatabaseManager(uninitialized_database_url)
    try:
        async with db_manager.engine.connect() as connection:
            revision = await connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            assert revision == load_migration_revision_contract().head

            installation = (
                await connection.execute(
                    text("SELECT status, completed_at FROM public.installation_state WHERE id = 1")
                )
            ).one()
            assert tuple(installation) == ("PENDING", None)

            has_admin = await connection.scalar(
                text("SELECT EXISTS (SELECT 1 FROM users WHERE role = 'ADMIN' AND is_active)")
            )
            assert has_admin is False
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_runtime_login_provisioning_reads_back_against_target_database(
    uninitialized_database_url: str,
) -> None:
    """The bootstrap login must authenticate and run permission checks on the application DB."""
    login = f"runtime_bootstrap_{uuid4().hex[:12]}"
    password = "runtime-bootstrap-password"
    credential = RuntimeDatabaseCredential(login=login, password=SecretStr(password))
    admin_url = make_url(uninitialized_database_url).set(database="postgres").render_as_string(hide_password=False)

    try:
        result = await capability_role_provisioning.provision_runtime_login(
            uninitialized_database_url,
            credential=credential,
        )
        assert result.login == login

        runtime_url = (
            make_url(uninitialized_database_url)
            .set(username=login, password=password)
            .render_as_string(hide_password=False)
        )
        db_manager = DatabaseManager(runtime_url)
        try:
            async with db_manager.engine.connect() as connection:
                identity = (await connection.execute(text("SELECT current_user, current_database()"))).one()
                assert tuple(identity) == (login, make_url(uninitialized_database_url).database)
        finally:
            await db_manager.close()
    finally:
        await drop_database_login(admin_url, login=login)
