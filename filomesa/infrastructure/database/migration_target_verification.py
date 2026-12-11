"""PostgreSQL authority, lock, and current-target checks for migrations."""

from __future__ import annotations

from typing import cast

from sqlalchemy import Connection, text

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.current_artifacts import (
    CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION,
    assert_protected_trigger_catalog,
)
from filomesa.infrastructure.database.current_operator_password_reset_artifacts import (
    OPERATOR_PASSWORD_RESET_FUNCTION,
    OPERATOR_PASSWORD_RESET_SEARCH_PATH,
    OPERATOR_PASSWORD_RESET_SIGNATURE,
    OPERATOR_PASSWORD_RESET_TABLES,
)
from filomesa.infrastructure.database.migration_table_permissions import table_permission_issues
from filomesa.infrastructure.database.migrations import MigrationRevision
from filomesa.infrastructure.database.runtime_write_contract import OPERATOR_DATABASE_ROLE, RUNTIME_DATABASE_ROLE
from filomesa.infrastructure.database.schema_verification import verify_schema

_MIGRATION_LOCK_NAME = "filomesa-database-migration"
_REQUIRED_FUNCTIONS = (
    "enforce_runtime_write_epoch",
    "current_runtime_write_epoch_id",
    "current_runtime_write_epoch_readiness",
    CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION,
    OPERATOR_PASSWORD_RESET_FUNCTION,
)


def require_provisioning_authority(connection: Connection) -> str:
    """Require the unbound database owner and public-schema creation authority."""
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    row = connection.execute(
        text(
            """
            SELECT
                session_user,
                current_user,
                pg_has_role(session_user, database_owner.oid, 'USAGE'),
                has_schema_privilege(session_user, 'public', 'CREATE')
            FROM pg_database database
            JOIN pg_roles database_owner ON database_owner.oid = database.datdba
            WHERE database.datname = current_database()
            """
        )
    ).one()
    session_user = cast(str, row[0])
    if row[1] != session_user or row[2] is not True or row[3] is not True:
        raise AppException(
            DatabaseErrorCode.MIGRATION_AUTHORITY_REQUIRED,
            "Database migration commands require the provisioning database owner authority",
        )
    return session_user


def acquire_migration_lock(connection: Connection) -> None:
    """Acquire the shared transaction-scoped migration lock."""
    acquired = connection.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:lock_name, 0))"),
        {"lock_name": _MIGRATION_LOCK_NAME},
    )
    if acquired is not True:
        raise AppException(
            DatabaseErrorCode.MIGRATION_LOCK_UNAVAILABLE,
            "Another migration operation holds the database migration lock",
        )


def current_database_target_issues(connection: Connection) -> tuple[str, ...]:
    """Return focused current schema, artifact, readiness, role, and grant issues."""
    issues = [*_schema_and_trigger_issues(connection), *_function_issues(connection)]
    issues.extend(_operator_password_reset_issues(connection))
    table_presence = _required_table_presence(connection)
    issues.extend(_data_readiness_issues(connection, table_presence=table_presence))
    issues.extend(_role_issues(connection))
    issues.extend(table_permission_issues(connection, table_presence=table_presence))
    return tuple(issues)


def assert_version_table_contract(
    connection: Connection,
    *,
    target_revision: MigrationRevision,
) -> None:
    """Read back the version row and runtime/provisioning permission split."""
    session_user = require_provisioning_authority(connection)
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    row = connection.execute(
        text(
            """
            SELECT
                (SELECT version_num FROM public.alembic_version),
                has_table_privilege(:runtime_role, 'public.alembic_version', 'SELECT'),
                has_table_privilege(:runtime_role, 'public.alembic_version', 'INSERT,UPDATE,DELETE'),
                has_table_privilege(:session_user, 'public.alembic_version', 'INSERT,UPDATE,DELETE')
            """
        ),
        {
            "runtime_role": RUNTIME_DATABASE_ROLE,
            "session_user": session_user,
        },
    ).one()
    if tuple(row) != (target_revision, True, False, True):
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            "Alembic version row or database permission read-back did not match the migration contract",
        )


def _schema_and_trigger_issues(connection: Connection) -> tuple[str, ...]:
    issues: list[str] = []
    drift = verify_schema(connection)
    if drift.has_drift:
        issues.append(f"schema drift: {drift.model_dump()!r}")
    try:
        assert_protected_trigger_catalog(connection)
    except AppException as error:
        issues.append(error.message or error.error_code.value)
    return tuple(issues)


def _function_issues(connection: Connection) -> tuple[str, ...]:
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    function_rows = connection.execute(
        text(
            """
            SELECT required.name, to_regproc('public.' || required.name) IS NOT NULL
            FROM unnest(CAST(:names AS text[])) AS required(name)
            ORDER BY required.name
            """
        ),
        {"names": list(_REQUIRED_FUNCTIONS)},
    )
    missing_functions = [cast(str, row[0]) for row in function_rows if row[1] is not True]
    if missing_functions:
        return (f"missing required functions: {missing_functions!r}",)
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    function_permissions = connection.execute(
        text(
            """
            SELECT
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                    to_regprocedure('public.current_runtime_write_epoch_id()'), 'EXECUTE'
                ),
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                    to_regprocedure('public.current_runtime_write_epoch_readiness()'), 'EXECUTE'
                ),
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :operator_role),
                    to_regprocedure('public.current_runtime_write_epoch_readiness()'), 'EXECUTE'
                ),
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :operator_role),
                    to_regproc('public.cutover_migrate_entrypoint'), 'EXECUTE'
                ),
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                    to_regproc('public.cutover_migrate_entrypoint'), 'EXECUTE'
                ),
                has_function_privilege(
                    'public', to_regprocedure('public.current_runtime_write_epoch_readiness()'), 'EXECUTE'
                )
            """
        ),
        {
            "runtime_role": RUNTIME_DATABASE_ROLE,
            "operator_role": OPERATOR_DATABASE_ROLE,
        },
    ).one()
    if tuple(function_permissions) != (True, True, True, True, False, False):
        return ("required database function grants do not match the current contract",)
    return ()


def _operator_password_reset_issues(connection: Connection) -> tuple[str, ...]:
    reset_function = f"public.{OPERATOR_PASSWORD_RESET_FUNCTION}({OPERATOR_PASSWORD_RESET_SIGNATURE})"
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    row = connection.execute(
        text(
            """
            SELECT
                reset_function.prosecdef,
                CAST(:search_path AS text) = ANY(coalesce(reset_function.proconfig, ARRAY[]::text[])),
                reset_function.proowner = database.datdba,
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :operator_role), reset_function.oid, 'EXECUTE'
                ),
                has_function_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :runtime_role), reset_function.oid, 'EXECUTE'
                ),
                has_function_privilege('public', reset_function.oid, 'EXECUTE'),
                (
                    SELECT bool_and(
                        to_regclass('public.' || reset_table) IS NULL
                        OR NOT has_table_privilege(
                            (SELECT oid FROM pg_roles WHERE rolname = :operator_role),
                            'public.' || reset_table, 'SELECT,INSERT,UPDATE,DELETE'
                        )
                    )
                    FROM unnest(CAST(:reset_tables AS text[])) AS reset(reset_table)
                )
            FROM pg_proc reset_function
            JOIN pg_database database ON database.datname = current_database()
            WHERE reset_function.oid = to_regprocedure(:reset_function)
            """
        ),
        {
            "reset_function": reset_function,
            "search_path": OPERATOR_PASSWORD_RESET_SEARCH_PATH,
            "operator_role": OPERATOR_DATABASE_ROLE,
            "runtime_role": RUNTIME_DATABASE_ROLE,
            "reset_tables": list(OPERATOR_PASSWORD_RESET_TABLES),
        },
    ).one_or_none()
    if row is not None and tuple(row) == (True, True, True, True, False, False, True):
        return ()
    return ("operator password reset function attributes or grants do not match the current contract",)


def _required_table_presence(connection: Connection) -> tuple[bool, bool]:
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    row = connection.execute(
        text(
            """
            SELECT
                to_regclass('public.runtime_write_epochs') IS NOT NULL,
                to_regclass('public.users') IS NOT NULL
            """
        )
    ).one()
    return cast(tuple[bool, bool], tuple(row))


def _data_readiness_issues(
    connection: Connection,
    *,
    table_presence: tuple[bool, bool],
) -> tuple[str, ...]:
    if table_presence != (True, True):
        return ()
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    row_counts = connection.execute(
        text(
            """
            SELECT
                (SELECT count(*) FROM public.runtime_write_epochs WHERE active),
                (SELECT count(*) FROM public.users WHERE role = 'ADMIN' AND is_active)
            """
        )
    ).one()
    issues: list[str] = []
    if row_counts[0] != 1:
        issues.append("expected exactly one active runtime-write epoch")
    if row_counts[1] < 1:
        issues.append("expected at least one active administrator")
    return tuple(issues)


def _role_issues(connection: Connection) -> tuple[str, ...]:
    # lint: raw-sql-exempt - PostgreSQL catalogs and role functions verify migration and runtime readiness.
    role_state = connection.execute(
        text(
            """
            SELECT
                runtime_role.rolname IS NOT NULL,
                operator_role.rolname IS NOT NULL,
                NOT (
                    runtime_role.rolcanlogin OR runtime_role.rolsuper OR runtime_role.rolinherit
                    OR runtime_role.rolcreatedb OR runtime_role.rolcreaterole
                    OR runtime_role.rolreplication OR runtime_role.rolbypassrls
                    OR operator_role.rolcanlogin OR operator_role.rolsuper OR operator_role.rolinherit
                    OR operator_role.rolcreatedb OR operator_role.rolcreaterole
                    OR operator_role.rolreplication OR operator_role.rolbypassrls
                ),
                NOT pg_has_role(runtime_role.oid, operator_role.oid, 'MEMBER'),
                NOT pg_has_role(operator_role.oid, runtime_role.oid, 'MEMBER')
            FROM (SELECT 1) AS singleton
            LEFT JOIN pg_roles runtime_role ON runtime_role.rolname = :runtime_role
            LEFT JOIN pg_roles operator_role ON operator_role.rolname = :operator_role
            """
        ),
        {
            "runtime_role": RUNTIME_DATABASE_ROLE,
            "operator_role": OPERATOR_DATABASE_ROLE,
        },
    ).one()
    if tuple(role_state) == (True, True, True, True, True):
        return ()
    return ("required database capability role attributes are invalid",)
