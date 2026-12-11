"""Current runtime write epoch artifacts."""

from __future__ import annotations

from typing import cast

from sqlalchemy import text
from sqlalchemy.engine import Connection

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WriteEpochId
from filomesa.infrastructure.database.runtime_write_contract import (
    CONTROL_TABLES,
    OPERATOR_DATABASE_ROLE,
    PROTECTED_TABLE_OPERATIONS,
    PROTECTED_TABLES,
    RUNTIME_DATABASE_ROLE,
    RUNTIME_EPOCH_SETTING,
    RuntimeWriteEpochMaterial,
)


def trigger_name(table: str, operation: str) -> str:
    """Return the stable trigger name for one protected operation."""
    return f"trg_runtime_epoch_{table}_{operation.lower()}"


def epoch_function_sql() -> str:
    """Return the database-owned runtime epoch guard."""
    return f"""
        CREATE OR REPLACE FUNCTION enforce_runtime_write_epoch()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            supplied_token text;
        BEGIN
            supplied_token := current_setting('{RUNTIME_EPOCH_SETTING}', true);
            IF (
                supplied_token IS NULL OR supplied_token = '' OR NOT EXISTS (
                SELECT 1
                FROM public.runtime_write_epochs
                WHERE active
                  AND token_digest = encode(public.digest(supplied_token, 'sha256'), 'hex')
                )
            ) THEN
                RAISE EXCEPTION 'runtime write epoch rejected'
                    USING ERRCODE = '42501';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$;
    """


def active_epoch_identity_function_sql() -> str:
    """Expose only the active non-secret identity to runtime repositories."""
    return """
        CREATE OR REPLACE FUNCTION current_runtime_write_epoch_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT id
            FROM public.runtime_write_epochs
            WHERE active
        $$;
    """


def active_epoch_readiness_function_sql() -> str:
    """Expose active epoch readiness fields without granting control-table access."""
    return """
        CREATE OR REPLACE FUNCTION current_runtime_write_epoch_readiness()
        RETURNS TABLE (
            id uuid,
            token_digest varchar(64),
            release_identity varchar(160),
            release_generation integer
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT
                runtime_write_epochs.id,
                runtime_write_epochs.token_digest,
                runtime_write_epochs.release_identity,
                runtime_write_epochs.release_generation
            FROM public.runtime_write_epochs
            WHERE runtime_write_epochs.active
        $$;
    """


def trigger_statements() -> tuple[str, ...]:
    """Yield one independently inspectable trigger statement per inventory row."""
    statements: list[str] = []
    for table, operation in sorted(PROTECTED_TABLE_OPERATIONS):
        name = trigger_name(table, operation)
        statements.append(f"DROP TRIGGER IF EXISTS {name} ON {table}")
        statements.append(
            f"CREATE TRIGGER {name} "
            f"BEFORE {operation} ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION enforce_runtime_write_epoch()"
        )
    return tuple(statements)


def database_role_statements() -> tuple[str, ...]:
    """Return the operator-owned role and permission setup."""
    protected_tables = ", ".join(PROTECTED_TABLES)
    control_tables = ", ".join(CONTROL_TABLES)
    return (
        f"""
        DO $$
        DECLARE
            runtime_role record;
            operator_role record;
        BEGIN
            SELECT * INTO runtime_role
            FROM pg_roles
            WHERE rolname = '{RUNTIME_DATABASE_ROLE}';
            SELECT * INTO operator_role
            FROM pg_roles
            WHERE rolname = '{OPERATOR_DATABASE_ROLE}';

            IF runtime_role IS NULL OR operator_role IS NULL THEN
                RAISE EXCEPTION 'database capability roles must be provisioned before current artifacts';
            END IF;

            IF runtime_role.rolcanlogin OR runtime_role.rolsuper OR runtime_role.rolinherit
                OR runtime_role.rolcreatedb OR runtime_role.rolcreaterole
                OR runtime_role.rolreplication OR runtime_role.rolbypassrls
                OR operator_role.rolcanlogin OR operator_role.rolsuper OR operator_role.rolinherit
                OR operator_role.rolcreatedb OR operator_role.rolcreaterole
                OR operator_role.rolreplication OR operator_role.rolbypassrls THEN
                RAISE EXCEPTION 'database capability roles have unsafe attributes';
            END IF;

            IF pg_has_role('{RUNTIME_DATABASE_ROLE}', '{OPERATOR_DATABASE_ROLE}', 'MEMBER')
                OR pg_has_role('{OPERATOR_DATABASE_ROLE}', '{RUNTIME_DATABASE_ROLE}', 'MEMBER') THEN
                RAISE EXCEPTION 'database capability roles must be disjoint';
            END IF;
        END;
        $$
        """,
        f"GRANT USAGE ON SCHEMA public TO {RUNTIME_DATABASE_ROLE}, {OPERATOR_DATABASE_ROLE}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {RUNTIME_DATABASE_ROLE}",
        f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {RUNTIME_DATABASE_ROLE}",
        f"REVOKE ALL ON {control_tables} FROM PUBLIC, {RUNTIME_DATABASE_ROLE}",
        f"GRANT SELECT ON installation_state TO {RUNTIME_DATABASE_ROLE}",
        f"GRANT SELECT ON setup_claims TO {RUNTIME_DATABASE_ROLE}",
        f"REVOKE ALL ON {protected_tables} FROM {OPERATOR_DATABASE_ROLE}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON {protected_tables} TO {RUNTIME_DATABASE_ROLE}",
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON {control_tables} TO {OPERATOR_DATABASE_ROLE}",
        "REVOKE ALL ON FUNCTION current_runtime_write_epoch_id() FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION current_runtime_write_epoch_id() TO {RUNTIME_DATABASE_ROLE}",
        "REVOKE ALL ON FUNCTION current_runtime_write_epoch_readiness() FROM PUBLIC",
        (
            "GRANT EXECUTE ON FUNCTION current_runtime_write_epoch_readiness() "
            f"TO {RUNTIME_DATABASE_ROLE}, {OPERATOR_DATABASE_ROLE}"
        ),
    )


def configure_database_roles(conn: Connection) -> None:
    """Create fixed non-login roles and enforce their permission matrix."""
    for statement in database_role_statements():
        # lint: raw-sql-exempt - PostgreSQL write-fence DDL, catalog reads, and locked epoch writes are database-owned.
        conn.execute(text(statement))


def protected_trigger_catalog(conn: Connection) -> frozenset[tuple[str, str, str]]:
    """Read the installed protected trigger identities from PostgreSQL."""
    # lint: raw-sql-exempt - PostgreSQL write-fence DDL, catalog reads, and locked epoch writes are database-owned.
    result = conn.execute(
        text(
            """
            SELECT table_class.relname AS table_name, trigger.tgname, event.operation
            FROM pg_trigger trigger
            JOIN pg_class table_class ON table_class.oid = trigger.tgrelid
            JOIN pg_namespace namespace ON namespace.oid = table_class.relnamespace
            CROSS JOIN LATERAL (
                VALUES
                    ('INSERT', 4),
                    ('DELETE', 8),
                    ('UPDATE', 16)
            ) AS event(operation, event_bit)
            WHERE namespace.nspname = 'public'
              AND NOT trigger.tgisinternal
              AND trigger.tgname LIKE 'trg_runtime_epoch_%'
              AND (trigger.tgtype::integer & event.event_bit) <> 0
            """
        )
    )
    return frozenset((cast(str, row[0]), cast(str, row[1]), cast(str, row[2])) for row in result)


def assert_protected_trigger_catalog(conn: Connection) -> None:
    """Fail when Python inventory and the installed DB catalog differ."""
    expected = frozenset(
        (table, trigger_name(table, operation), operation) for table, operation in PROTECTED_TABLE_OPERATIONS
    )
    actual = protected_trigger_catalog(conn)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            f"Protected trigger catalog mismatch: missing={missing!r}, extra={extra!r}",
        )


def activate_runtime_write_epoch(
    conn: Connection,
    *,
    epoch: RuntimeWriteEpochMaterial,
    expected_active_epoch_id: WriteEpochId | None,
) -> None:
    """Conditionally activate digest-only epoch state in the caller transaction."""
    active_epoch_id: WriteEpochId | None = cast(
        WriteEpochId | None,
        # lint: raw-sql-exempt - PostgreSQL write-fence DDL, catalog reads, and locked epoch writes are database-owned.
        conn.execute(text("SELECT id FROM runtime_write_epochs WHERE active FOR UPDATE")).scalar_one_or_none(),
    )
    if active_epoch_id != expected_active_epoch_id:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Active runtime write epoch changed before activation",
        )
    if active_epoch_id is not None:
        # lint: raw-sql-exempt - PostgreSQL write-fence DDL, catalog reads, and locked epoch writes are database-owned.
        conn.execute(
            text(
                """
                UPDATE runtime_write_epochs
                SET active = false, retired_at = now()
                WHERE id = :expected_active_epoch_id AND active
                """
            ),
            {"expected_active_epoch_id": active_epoch_id},
        )
    # lint: raw-sql-exempt - PostgreSQL write-fence DDL, catalog reads, and locked epoch writes are database-owned.
    conn.execute(
        text(
            """
            INSERT INTO runtime_write_epochs (
                id,
                token_digest,
                release_identity,
                release_generation,
                active,
                activated_at,
                created_at
            )
            VALUES (
                :write_epoch_id,
                :token_digest,
                :release_identity,
                :release_generation,
                true,
                now(),
                now()
            )
            """
        ),
        {
            "write_epoch_id": epoch.write_epoch_id,
            "token_digest": epoch.token_digest,
            "release_identity": epoch.release_identity,
            "release_generation": epoch.release_generation,
        },
    )
