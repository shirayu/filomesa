"""Shared PostgreSQL capability-role provisioning for tests that connect as a real server.

`filomesa_runtime`/`filomesa_operator` are cluster-global NOLOGIN roles; production
current database artifact provisioning requires them to already exist. Any test
harness that starts the real server (which binds its transactions to one of these
roles via `bind_database_role`) must provision a disjoint, non-superuser login that is
a member of the required role before handing a connection URL to the server.
"""

from __future__ import annotations

import asyncpg
from sqlalchemy.engine import make_url

from filomesa.infrastructure.database.capability_role_provisioning import (
    provision_capability_roles as _provision_capability_roles,
)


def asyncpg_url(sqlalchemy_url: str) -> str:
    """Strip the SQLAlchemy driver suffix so asyncpg can connect directly."""
    return make_url(sqlalchemy_url).set(drivername="postgresql").render_as_string(hide_password=False)


async def provision_test_capability_roles(admin_url: str) -> None:
    """Use the production role provisioner and its cluster-wide serialization lock."""
    await _provision_capability_roles(admin_url)


async def create_database_login(
    admin_url: str,
    *,
    login: str,
    password: str,
    capability_role: str,
) -> None:
    """Create a disjoint, non-superuser login bound to exactly one capability role."""
    conn = await asyncpg.connect(asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_login = '"' + login.replace('"', '""') + '"'
        quoted_password = password.replace("'", "''")
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            f"CREATE ROLE {quoted_login} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            f"INHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{quoted_password}'"
        )
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            f"GRANT {capability_role} TO {quoted_login}"
        )
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def drop_database_login(admin_url: str, *, login: str) -> None:
    """Drop a previously provisioned login."""
    conn = await asyncpg.connect(asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted_login = '"' + login.replace('"', '""') + '"'
        await conn.execute(f"DROP ROLE IF EXISTS {quoted_login}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
