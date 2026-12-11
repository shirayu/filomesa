from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlmodel import SQLModel

import filomesa.infrastructure.database.models  # pyright: ignore[reportUnusedImport] # noqa: F401

config = context.config
if config.config_file_name is not None:
    # disable_existing_loggers=False: the default (True) permanently disables every
    # logger not listed in alembic.ini's [loggers] section (e.g. filomesa.*) for the
    # rest of the process, silently dropping application log records after migrations run.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = SQLModel.metadata


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table="alembic_version",
        version_table_schema="public",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    database_url = os.environ.get("FILOMESA_DATABASE_PROVISIONING_URL") or os.environ.get("FILOMESA_DATABASE_URL")
    if not database_url:
        raise RuntimeError("FILOMESA_DATABASE_PROVISIONING_URL is required for Alembic commands")
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = database_url
    connectable = async_engine_from_config(section, prefix="sqlalchemy.", pool_pre_ping=True)
    async with connectable.connect() as connection:
        await connection.run_sync(run_migrations)
    await connectable.dispose()


shared_connection = config.attributes.get("connection")
if isinstance(shared_connection, Connection):
    run_migrations(shared_connection)
elif context.is_offline_mode():
    raise RuntimeError("Offline Alembic execution is not part of the database migration contract")
else:
    asyncio.run(run_async_migrations())
