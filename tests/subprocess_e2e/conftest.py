"""Fixtures for real-subprocess process-result/exit/resource tests (real-subprocess-resource-exit)."""

from __future__ import annotations

import asyncio
import os
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from tests.database_bootstrap_urls import select_test_database_provisioning_url
from tests.subprocess_e2e.server_process import (
    create_disposable_database,
    drop_database_login,
    drop_disposable_database,
    initialize_schema_and_runtime_login,
    unique_test_database_name,
)

DEFAULT_TEST_DB_BASE_URL = "postgresql+asyncpg://filomesa:dev-only-postgres-password@db:5432/filomesa"
SUBPROCESS_E2E_DATABASE_URL_ENV = "FILOMESA_SUBPROCESS_E2E_DATABASE_URL"


def _test_db_base_url() -> str:
    return select_test_database_provisioning_url(
        env=os.environ,
        explicit_env=SUBPROCESS_E2E_DATABASE_URL_ENV,
        default_url=DEFAULT_TEST_DB_BASE_URL,
    )


@pytest.fixture
def test_db_url() -> Generator[str]:
    """A disposable, schema-initialized Postgres database bound to a real `filomesa_runtime`
    login, with a single admin user and an active runtime write epoch.

    Created fresh per test and torn down afterward (database + disposable runtime login)
    so each scenario (clean stop, startup fatal, runtime fatal) starts from a known-clean
    database that can actually pass `server start`'s production role/epoch checks —
    mirroring tests/integration/conftest.py's `isolated_runtime_database_url` fixture.
    """
    base_url = _test_db_base_url()
    db_name = unique_test_database_name()
    admin_database_url = make_url(base_url).set(database=db_name).render_as_string(hide_password=False)

    asyncio.run(create_disposable_database(base_url, db_name))
    runtime_database_url = None
    try:
        runtime_database_url = asyncio.run(initialize_schema_and_runtime_login(admin_database_url, base_url))
        yield runtime_database_url
    finally:
        if runtime_database_url is not None:
            runtime_login = make_url(runtime_database_url).username
            if runtime_login is not None:
                asyncio.run(drop_database_login(base_url, runtime_login))
        asyncio.run(drop_disposable_database(base_url, db_name))


@pytest.fixture
def server_log_path() -> Generator[Path]:
    with tempfile.TemporaryDirectory(prefix="real_subprocess_resource_exit-server-log-") as tmp_dir:
        yield Path(tmp_dir) / "server.log"
