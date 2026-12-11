"""Real-subprocess coverage that `setup complete --input-fd` never leaks secrets.

Runs the actual `filomesa setup complete` entrypoint as a separate OS process,
feeding the claim token and admin password only through a pipe file
descriptor. Asserts the secrets never appear in captured stdout/stderr or in
the subprocess's own exception output on a deliberately wrong claim. The CLI
parser's accepted arguments are covered separately by a unit test.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import uuid

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from tests.database_bootstrap_urls import select_test_database_provisioning_url
from tests.subprocess_e2e.server_process import (
    create_disposable_database,
    drop_database_login,
    drop_disposable_database,
    provision_capability_roles,
    run_setup_complete_subprocess,
    unique_test_database_name,
)

pytestmark = pytest.mark.integration

_DEFAULT_BASE_URL = "postgresql+asyncpg://filomesa:dev-only-postgres-password@db:5432/filomesa"
_BASE_URL_ENV = "FILOMESA_SUBPROCESS_E2E_DATABASE_URL"
_SECRET_TOKEN = "NoLeakToken_1234567890"
_SECRET_PASSWORD = "N0-Le4k-Admin-Passw0rd!"


def _base_url() -> str:
    return select_test_database_provisioning_url(
        env=os.environ, explicit_env=_BASE_URL_ENV, default_url=_DEFAULT_BASE_URL
    )


def _admin_dsn(sqlalchemy_url: str) -> str:
    url = make_url(sqlalchemy_url)
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


async def _create_login(base_url: str, *, capability_role: str) -> tuple[str, str]:
    login = f"no_leak_{capability_role}_{uuid.uuid4().hex[:12]}"
    password = f"{capability_role}_{uuid.uuid4().hex}"
    conn = await asyncpg.connect(_admin_dsn(base_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_login = '"' + login.replace('"', '""') + '"'
        quoted_password = password.replace("'", "''")
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            f"CREATE ROLE {quoted_login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"INHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{quoted_password}'"
        )
        await conn.execute(f"GRANT {capability_role} TO {quoted_login}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    return login, password


async def _provision_pending_database(admin_database_url: str) -> None:
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager
    from tests.settings_factory import make_test_settings

    db_manager = DatabaseManager(admin_database_url)
    try:
        manager = create_database_provisioning_manager(db_manager, make_test_settings(admin_database_url))
        initialized = await manager.initialize_database()
        if initialized is None:
            raise RuntimeError("Failed to provision the disposable pending-setup database")
    finally:
        await db_manager.close()


def _run_setup_complete(
    *, runtime_url: str, claim_generation: int, claim_token: str, admin_password: str
) -> subprocess.CompletedProcess[str]:
    payload = json.dumps(
        {
            "claim_generation": claim_generation,
            "claim_token": claim_token,
            "admin_username": "no-leak-admin",
            "admin_email": None,
            "admin_password": admin_password,
        }
    )
    read_fd, write_fd = os.pipe()
    os.write(write_fd, payload.encode("utf-8"))
    os.close(write_fd)
    try:
        return run_setup_complete_subprocess(runtime_url=runtime_url, input_fd=read_fd)
    finally:
        os.close(read_fd)


@pytest.fixture
def pending_setup_subprocess_urls():
    base_url = _base_url()
    db_name = unique_test_database_name(prefix="filomesa_no_leak")
    admin_database_url = make_url(base_url).set(database=db_name).render_as_string(hide_password=False)

    asyncio.run(create_disposable_database(base_url, db_name))
    asyncio.run(provision_capability_roles(base_url))
    asyncio.run(_provision_pending_database(admin_database_url))
    operator_login, operator_password = asyncio.run(_create_login(base_url, capability_role="filomesa_operator"))
    runtime_login, runtime_password = asyncio.run(_create_login(base_url, capability_role="filomesa_runtime"))

    operator_url = (
        make_url(admin_database_url)
        .set(username=operator_login, password=operator_password)
        .render_as_string(hide_password=False)
    )
    runtime_url = (
        make_url(admin_database_url)
        .set(username=runtime_login, password=runtime_password)
        .render_as_string(hide_password=False)
    )

    try:
        yield operator_url, runtime_url
    finally:
        asyncio.run(drop_database_login(base_url, operator_login))
        asyncio.run(drop_database_login(base_url, runtime_login))
        asyncio.run(drop_disposable_database(base_url, db_name))


async def _issue_claim_generation_and_digest(operator_url: str, token: str) -> int:
    import hashlib
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork

    db_manager = DatabaseManager(operator_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    uow = OperatorUnitOfWork(session_factory)
    now = datetime.now(UTC)
    async with uow:
        generation = await uow.setup_claim_issuer.issue(
            token_digest=hashlib.sha256(token.encode("ascii")).hexdigest(),
            issued_at=now,
            expires_at=now + timedelta(seconds=900),
        )
        await uow.commit()
    await db_manager.close()
    assert generation is not None
    return generation


def test_wrong_claim_is_rejected_without_leaking_secrets_in_output(
    pending_setup_subprocess_urls: tuple[str, str],
) -> None:
    operator_url, runtime_url = pending_setup_subprocess_urls
    generation = asyncio.run(_issue_claim_generation_and_digest(operator_url, "the-real-token-not-used-here"))

    result = _run_setup_complete(
        runtime_url=runtime_url,
        claim_generation=generation,
        claim_token=_SECRET_TOKEN,
        admin_password=_SECRET_PASSWORD,
    )

    assert result.returncode != 0
    combined_output = result.stdout + result.stderr
    assert "Setup Completion Failed" in combined_output
    assert "The setup claim is invalid, expired, or already used." in combined_output
    assert "Input Error" not in combined_output
    assert _SECRET_TOKEN not in result.stdout
    assert _SECRET_TOKEN not in result.stderr
    assert _SECRET_PASSWORD not in result.stdout
    assert _SECRET_PASSWORD not in result.stderr


def test_correct_claim_completes_and_never_leaks_secrets(pending_setup_subprocess_urls: tuple[str, str]) -> None:
    operator_url, runtime_url = pending_setup_subprocess_urls
    generation = asyncio.run(_issue_claim_generation_and_digest(operator_url, _SECRET_TOKEN))

    result = _run_setup_complete(
        runtime_url=runtime_url,
        claim_generation=generation,
        claim_token=_SECRET_TOKEN,
        admin_password=_SECRET_PASSWORD,
    )

    assert result.returncode == 0, result.stderr
    assert _SECRET_TOKEN not in result.stdout
    assert _SECRET_TOKEN not in result.stderr
    assert _SECRET_PASSWORD not in result.stdout
    assert _SECRET_PASSWORD not in result.stderr
