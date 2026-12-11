"""Operator-owned PostgreSQL capability role and login provisioning."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import asyncpg
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import make_url

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import RuntimeDatabaseCredential
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_database_permissions import (
    check_runtime_database_permissions_for_manager,
)
from filomesa.infrastructure.database.runtime_write_contract import (
    DatabaseRoleId,
    database_role_identity,
)


class CapabilityLoginProvisioningResult(BaseModel):
    """Secret-free result for one capability-bound login."""

    model_config = ConfigDict(frozen=True)

    login: str = Field(min_length=1)


def asyncpg_url(sqlalchemy_url: str) -> str:
    """Strip the SQLAlchemy driver suffix so asyncpg can connect directly."""
    return make_url(sqlalchemy_url).set(drivername="postgresql").render_as_string(hide_password=False)


def admin_database_url(sqlalchemy_url: str) -> str:
    """Return a URL for cluster-level provisioning commands."""
    return make_url(sqlalchemy_url).set(database="postgres").render_as_string(hide_password=False)


def _quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def provision_capability_roles(admin_url: str) -> None:
    """Create and normalize the cluster-global capability roles."""
    conn: Any = await asyncpg.connect(asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "SELECT pg_advisory_lock(hashtext('filomesa-capability-roles'))"
        )
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'filomesa_runtime') THEN
                    CREATE ROLE filomesa_runtime NOLOGIN;
                END IF;
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'filomesa_operator') THEN
                    CREATE ROLE filomesa_operator NOLOGIN;
                END IF;
            END;
            $$
            """
        )
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "ALTER ROLE filomesa_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOINHERIT NOREPLICATION NOBYPASSRLS"
        )
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "ALTER ROLE filomesa_operator NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOINHERIT NOREPLICATION NOBYPASSRLS"
        )
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "REVOKE filomesa_operator FROM filomesa_runtime"
        )
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "REVOKE filomesa_runtime FROM filomesa_operator"
        )
    finally:
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
            "SELECT pg_advisory_unlock(hashtext('filomesa-capability-roles'))"
        )
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def create_capability_login(
    admin_url: str,
    *,
    runtime_url: str,
    login: str,
    password: str,
    database_role: DatabaseRoleId,
    verify_runtime_permissions: bool = True,
) -> None:
    """Create or verify a non-owner login for exactly one capability role.

    Existing logins are never reset. Their attributes, capability membership,
    and password authentication are read back before the command succeeds.
    """
    role_name = database_role_identity(database_role).role_name
    conn: Any = await asyncpg.connect(asyncpg_url(admin_url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    fetchrow: Any = _get_fetchrow(conn)  # pyright: ignore[reportUnknownArgumentType]  # asyncpg lacks top-level stubs
    login_lock_acquired = False
    try:
        if callable(fetchrow):
            # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
            await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
                "SELECT pg_advisory_lock(hashtext($1))", f"filomesa-capability-login:{login}"
            )
            login_lock_acquired = True
        existing = None
        if fetchrow is not None:
            existing = await _fetchrow(
                fetchrow,
                """
                SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
                       rolinherit, rolreplication, rolbypassrls
                FROM pg_roles
                WHERE rolname = $1
                """,
                login,
            )
        if existing is None:
            # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
            await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
                f"CREATE ROLE {_quote_identifier(login)} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                f"INHERIT NOREPLICATION NOBYPASSRLS PASSWORD {_quote_literal(password)}"
            )
            # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
            await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
                f"GRANT {_quote_identifier(role_name)} TO {_quote_identifier(login)}"
            )
        if fetchrow is None:
            raise _database_contract_error(f"Database login {login} cannot be verified")
        role = await _fetchrow(
            fetchrow,
            """
            SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
                   rolinherit, rolreplication, rolbypassrls
            FROM pg_roles
            WHERE rolname = $1
            """,
            login,
        )
        if role is None:
            raise _database_contract_error(f"Database login {login} was not created")
        _validate_existing_login(role, login)
        membership = await _fetchrow(
            fetchrow,
            """
            SELECT
                pg_has_role($1, 'filomesa_runtime', 'MEMBER') AS runtime_member,
                pg_has_role($1, 'filomesa_operator', 'MEMBER') AS operator_member
            """,
            login,
        )
        if membership is None:
            raise _database_contract_error(f"Database login {login} has no capability membership")
        expected_key = "runtime_member" if database_role is DatabaseRoleId.RUNTIME else "operator_member"
        if not _has_exact_capability_membership(membership, expected_key):
            raise _database_contract_error(f"Database login {login} has an unsafe capability membership")
        await _verify_login_password(
            runtime_url,
            login=login,
            password=password,
            verify_runtime_permissions=verify_runtime_permissions,
        )
    finally:
        if login_lock_acquired:
            # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
            await conn.execute(  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
                "SELECT pg_advisory_unlock(hashtext($1))", f"filomesa-capability-login:{login}"
            )
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


def _validate_existing_login(row: Mapping[str, object], login: str) -> None:
    """Reject privileged or non-inheriting retained logins without echoing credentials."""
    safe_attributes = {
        "rolcanlogin": True,
        "rolsuper": False,
        "rolcreatedb": False,
        "rolcreaterole": False,
        "rolinherit": True,
        "rolreplication": False,
        "rolbypassrls": False,
    }
    if any(row.get(name) is not expected for name, expected in safe_attributes.items()):
        raise _database_contract_error(f"Database login {login} has unsafe role attributes")


def _has_exact_capability_membership(row: Mapping[str, object], expected_key: str) -> bool:
    other_key = "operator_member" if expected_key == "runtime_member" else "runtime_member"
    return row.get(expected_key) is True and all(row.get(key) is False for key in (other_key,))


def _get_fetchrow(connection: object) -> Any:
    """Adapt the optional asyncpg method because asyncpg has no top-level stubs."""
    return getattr(connection, "fetchrow", None)


async def _fetchrow(fetchrow: Any, query: str, *args: object) -> Mapping[str, object] | None:
    """Return a typed mapping from an untyped asyncpg row method."""
    row = await fetchrow(query, *args)
    if row is None:
        return None
    if not hasattr(row, "get"):
        raise _database_contract_error("Database metadata query returned an invalid row")
    return row


def _database_contract_error(message: str) -> AppException:
    return AppException(DatabaseErrorCode.QUERY_ERROR, message=message)


async def _verify_login_password(
    runtime_url: str,
    *,
    login: str,
    password: str,
    verify_runtime_permissions: bool = True,
) -> None:
    """Perform connection readback without logging the credential or URL."""
    url = make_url(runtime_url).set(username=login, password=password).render_as_string(hide_password=False)
    connection = None
    try:
        connection: Any = await asyncpg.connect(asyncpg_url(url))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
        # lint: raw-sql-exempt - PostgreSQL role DDL, membership, and advisory locks have no ORM equivalent.
        await connection.fetchval("SELECT current_user")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    except Exception as exc:
        raise AppException(
            DatabaseErrorCode.CONNECTION_ERROR,
            message=f"Database login {login} password readback failed",
        ) from exc
    finally:
        if connection is not None:  # pragma: no branch - connection failures re-raise before post-finally logic
            await connection.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    if verify_runtime_permissions:
        await _verify_runtime_database_permissions(runtime_url, login=login, password=password)


async def _verify_runtime_database_permissions(runtime_url: str, *, login: str, password: str) -> None:
    """Run the shared effective-permission checker through the target runtime database."""
    target_url = make_url(runtime_url).set(username=login, password=password).render_as_string(hide_password=False)
    manager = DatabaseManager(target_url)
    try:
        try:
            report = await check_runtime_database_permissions_for_manager(manager)
        except Exception as exc:
            raise AppException(
                DatabaseErrorCode.CONNECTION_ERROR,
                message=f"Database login {login} permission readback failed",
            ) from exc
        if not report.is_ready:
            raise AppException(
                DatabaseErrorCode.QUERY_ERROR,
                message=f"Database login {login} has unsafe runtime database permissions",
            )
    finally:
        await manager.close()


async def provision_runtime_login(
    provisioning_url: str,
    *,
    credential: RuntimeDatabaseCredential,
) -> CapabilityLoginProvisioningResult:
    """Provision a runtime-only login using credentials loaded from a secret bundle."""
    admin_url = admin_database_url(provisioning_url)
    await provision_capability_roles(admin_url)
    await create_capability_login(
        admin_url,
        runtime_url=provisioning_url,
        login=credential.login,
        password=credential.password.get_secret_value(),
        database_role=DatabaseRoleId.RUNTIME,
    )
    return CapabilityLoginProvisioningResult(login=credential.login)


async def provision_operator_login(
    provisioning_url: str,
    *,
    credential: RuntimeDatabaseCredential,
) -> CapabilityLoginProvisioningResult:
    """Provision the non-owner login used by operator-only database commands."""
    admin_url = admin_database_url(provisioning_url)
    await provision_capability_roles(admin_url)
    await create_capability_login(
        admin_url,
        runtime_url=provisioning_url,
        login=credential.login,
        password=credential.password.get_secret_value(),
        database_role=DatabaseRoleId.OPERATOR,
        verify_runtime_permissions=False,
    )
    return CapabilityLoginProvisioningResult(login=credential.login)
