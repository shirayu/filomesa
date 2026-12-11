"""Runtime database table-permission readiness checks."""

from __future__ import annotations

from typing import cast

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, text

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_write_contract import CONTROL_TABLES
from filomesa.infrastructure.logging import get_logger

_RUNTIME_DML_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE")
_ALEMBIC_VERSION_TABLE = "alembic_version"
logger = get_logger(__name__)


class RuntimeDatabasePermissionIssue(BaseModel):
    """One runtime database permission contract violation."""

    model_config = ConfigDict(frozen=True)

    object_name: str
    missing_privileges: tuple[str, ...]


class RuntimeDatabasePermissionReport(BaseModel):
    """Secret-free runtime database permission readiness result."""

    model_config = ConfigDict(frozen=True)

    issues: tuple[RuntimeDatabasePermissionIssue, ...]

    @property
    def is_ready(self) -> bool:
        """Return whether the runtime role matches the checked-in contract."""
        return not self.issues


def inspect_runtime_database_permissions(connection: Connection) -> RuntimeDatabasePermissionReport:
    """Inspect runtime table permissions using the connection's effective role."""
    # lint: raw-sql-exempt - PostgreSQL catalog privilege functions inspect effective runtime grants.
    rows = connection.execute(
        text(
            """
            SELECT
                c.relname AS table_name,
                has_schema_privilege(current_user, 'public', 'USAGE') AS schema_usage,
                has_table_privilege(current_user, c.oid, 'SELECT') AS can_select,
                has_table_privilege(current_user, c.oid, 'INSERT') AS can_insert,
                has_table_privilege(current_user, c.oid, 'UPDATE') AS can_update,
                has_table_privilege(current_user, c.oid, 'DELETE') AS can_delete
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
            ORDER BY c.relname
            """
        )
    ).mappings()

    issues: list[RuntimeDatabasePermissionIssue] = []
    for row in rows:
        table_name = cast(str, row["table_name"])
        if row["schema_usage"] is not True:
            issues.append(RuntimeDatabasePermissionIssue(object_name="public", missing_privileges=("USAGE",)))
            break

        if table_name in CONTROL_TABLES:
            expected_privileges: tuple[str, ...] = ()
        elif table_name == _ALEMBIC_VERSION_TABLE:
            expected_privileges = ("SELECT",)
        else:
            expected_privileges = _RUNTIME_DML_PRIVILEGES

        actual = {
            "SELECT": row["can_select"],
            "INSERT": row["can_insert"],
            "UPDATE": row["can_update"],
            "DELETE": row["can_delete"],
        }
        missing = tuple(privilege for privilege in expected_privileges if actual[privilege] is not True)
        if missing:
            issues.append(RuntimeDatabasePermissionIssue(object_name=table_name, missing_privileges=missing))

    return RuntimeDatabasePermissionReport(issues=tuple(issues))


async def check_runtime_database_permissions_for_manager(
    db_manager: DatabaseManager,
) -> RuntimeDatabasePermissionReport:
    """Check runtime permissions through the server's runtime database login."""
    async with db_manager.engine.connect() as connection:
        return await connection.run_sync(inspect_runtime_database_permissions)


async def verify_runtime_database_permissions_for_manager(db_manager: DatabaseManager) -> None:
    """Verify runtime permissions and raise a startup-safe remediation error."""
    report = await check_runtime_database_permissions_for_manager(db_manager)
    if report.is_ready:
        return

    message = format_runtime_database_permission_failure(report)
    logger.error("Runtime database permissions failed. Server startup aborted. %s", message)
    raise AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, message)


def format_runtime_database_permission_failure(report: RuntimeDatabasePermissionReport) -> str:
    """Format secret-free runtime permission remediation for operators."""
    details = "; ".join(f"{issue.object_name}: missing={','.join(issue.missing_privileges)}" for issue in report.issues)
    return (
        "Runtime database permission contract failed. "
        f"{details}. Restore current database artifacts with the provisioning owner. "
        "For a disposable development database, recreate it and run `task db:setup:database`; "
        "for a retained database, stop writers and run the reviewed `task db:repair:artifacts -- "
        "--confirm-quiesced` workflow."
    )


__all__ = [
    "RuntimeDatabasePermissionIssue",
    "RuntimeDatabasePermissionReport",
    "check_runtime_database_permissions_for_manager",
    "format_runtime_database_permission_failure",
    "inspect_runtime_database_permissions",
    "verify_runtime_database_permissions_for_manager",
]
