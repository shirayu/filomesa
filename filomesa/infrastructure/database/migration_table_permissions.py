"""Current database table permission verification."""

from sqlalchemy import Connection, text

from filomesa.infrastructure.database.runtime_write_contract import (
    CONTROL_TABLES,
    OPERATOR_DATABASE_ROLE,
    PROTECTED_TABLES,
    RUNTIME_DATABASE_ROLE,
)


def table_permission_issues(
    connection: Connection,
    *,
    table_presence: tuple[bool, bool],
) -> tuple[str, ...]:
    """Return a violation when runtime/operator table grants drift."""
    if table_presence != (True, True):
        return ()
    # lint: raw-sql-exempt - PostgreSQL privilege functions inspect effective target-role table grants.
    table_permissions = connection.execute(
        text(
            """
            SELECT
                (
                    SELECT bool_and(has_table_privilege(
                        (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                        'public.' || application_table.relname, 'SELECT,INSERT,UPDATE,DELETE'
                    ))
                    FROM pg_class application_table
                    JOIN pg_namespace application_schema
                      ON application_schema.oid = application_table.relnamespace
                    WHERE application_schema.nspname = 'public'
                      AND application_table.relkind IN ('r', 'p')
                      AND application_table.relname <> 'alembic_version'
                      AND application_table.relname <> ALL(CAST(:control_tables AS text[]))
                ),
                bool_and(NOT has_table_privilege(
                    (SELECT oid FROM pg_roles WHERE rolname = :operator_role),
                    'public.' || name, 'SELECT,INSERT,UPDATE,DELETE'
                )),
                (
                    SELECT bool_and(NOT has_table_privilege(
                        (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                        'public.' || control_name, 'INSERT'
                    ) AND NOT has_table_privilege(
                        (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                        'public.' || control_name, 'UPDATE'
                    ) AND NOT has_table_privilege(
                        (SELECT oid FROM pg_roles WHERE rolname = :runtime_role),
                        'public.' || control_name, 'DELETE'
                    ))
                    FROM unnest(CAST(:control_tables AS text[])) AS controls(control_name)
                ),
                (
                    SELECT bool_and(has_table_privilege(
                        (SELECT oid FROM pg_roles WHERE rolname = :operator_role),
                        'public.' || control_name, 'SELECT,INSERT,UPDATE,DELETE'
                    ))
                    FROM unnest(CAST(:control_tables AS text[])) AS controls(control_name)
                )
            FROM unnest(CAST(:protected_tables AS text[])) AS protected(name)
            """
        ),
        {
            "runtime_role": RUNTIME_DATABASE_ROLE,
            "operator_role": OPERATOR_DATABASE_ROLE,
            "protected_tables": list(PROTECTED_TABLES),
            "control_tables": list(CONTROL_TABLES),
        },
    ).one()
    if tuple(table_permissions) == (True, True, True, True):
        return ()
    return ("required database table grants do not match the current contract",)


__all__ = ["table_permission_issues"]
