"""Bind one database transaction to a checked-in capability role."""

from typing import cast

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.runtime_write_contract import (
    DatabaseRoleId,
    database_role_identity,
)


class DatabaseRoleBindingReceipt(BaseModel):
    """Non-secret proof of the login and effective capability role."""

    model_config = ConfigDict(frozen=True)

    session_user: str
    current_user: str
    database_role: DatabaseRoleId


async def bind_database_role(
    session: AsyncSession,
    database_role: DatabaseRoleId,
) -> DatabaseRoleBindingReceipt:
    """Validate a disjoint login principal and bind its transaction-local role."""
    registration = database_role_identity(database_role)
    forbidden_registration = database_role_identity(registration.forbidden_role)
    required_role = registration.role_name
    forbidden_role = forbidden_registration.role_name
    identity = (
        # lint: raw-sql-exempt - PostgreSQL catalogs and transaction-local SET ROLE establish runtime identity.
        await session.execute(
            text(
                """
                SELECT
                    session_user,
                    login_role.rolsuper,
                    login_role.rolcreaterole,
                    login_role.rolreplication,
                    login_role.rolbypassrls,
                    login_role.rolcreatedb,
                    COALESCE(pg_has_role(session_user, required_role.oid, 'MEMBER'), false),
                    COALESCE(pg_has_role(session_user, forbidden_role.oid, 'MEMBER'), false),
                    EXISTS (
                        SELECT 1
                        FROM pg_class owned_table
                        JOIN pg_namespace owned_namespace
                          ON owned_namespace.oid = owned_table.relnamespace
                        WHERE owned_namespace.nspname = 'public'
                          AND owned_table.relkind IN ('r', 'p')
                          AND owned_table.relowner = login_role.oid
                    ),
                    EXISTS (
                        SELECT 1
                        FROM pg_namespace owned_namespace
                        WHERE owned_namespace.nspname = 'public'
                          AND owned_namespace.nspowner = login_role.oid
                    )
                FROM pg_roles login_role
                LEFT JOIN pg_roles required_role ON required_role.rolname = :required_role
                LEFT JOIN pg_roles forbidden_role ON forbidden_role.rolname = :forbidden_role
                WHERE login_role.rolname = session_user
                """
            ),
            {
                "required_role": required_role,
                "forbidden_role": forbidden_role,
            },
        )
    ).one()
    session_user = cast(str, identity[0])
    prohibited_identity = any(cast(bool, value) for value in identity[1:6])
    required_member = cast(bool, identity[6])
    forbidden_member = cast(bool, identity[7])
    owns_public_table = cast(bool, identity[8])
    owns_public_schema = cast(bool, identity[9])
    if prohibited_identity or not required_member or forbidden_member or owns_public_table or owns_public_schema:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"Database login identity is not authorized for the {database_role.value} capability role",
        )

    # lint: raw-sql-exempt - PostgreSQL catalogs and transaction-local SET ROLE establish runtime identity.
    await session.execute(text(f"SET LOCAL ROLE {required_role}"))
    # lint: raw-sql-exempt - PostgreSQL catalogs and transaction-local SET ROLE establish runtime identity.
    effective_role = cast(str, (await session.execute(text("SELECT current_user"))).scalar_one())
    if effective_role != required_role:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"Expected effective database role {required_role!r}",
        )
    return DatabaseRoleBindingReceipt(
        session_user=session_user,
        current_user=effective_role,
        database_role=database_role,
    )
