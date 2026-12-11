"""Tests for PostgreSQL integration-test database isolation fixtures."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


def test_postgres_test_database_name_includes_worker(postgres_test_database_name: str, worker_id: str) -> None:
    """The generated database name should include the pytest worker id."""
    assert postgres_test_database_name.startswith("filomesa_test_")
    assert worker_id.replace("-", "_").lower() in postgres_test_database_name
    assert len(postgres_test_database_name) <= 63


async def _table_names(database_url: str) -> set[str]:
    engine = create_async_engine(database_url, echo=False)
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_postgres_test_database_has_migrated_schema(postgres_test_database_url: str) -> None:
    """The worker database should exist and have the application schema."""
    table_names = await _table_names(postgres_test_database_url)

    assert "users" in table_names
    assert "system_config" in table_names


@pytest.mark.asyncio
async def test_db_session_uses_postgres_worker_database(
    db_session: AsyncSession, postgres_test_database_name: str
) -> None:
    """The shared db_session fixture should connect to the worker PostgreSQL DB."""
    result = await db_session.execute(text("select current_database()"))

    assert result.scalar_one() == postgres_test_database_name
