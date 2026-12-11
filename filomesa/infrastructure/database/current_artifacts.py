"""Facade for current PostgreSQL artifacts installed during fresh provisioning."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

from filomesa.infrastructure.database.current_backfill_artifacts import (
    legacy_graph_validation_sql,
    settlement_backfill_sql,
)
from filomesa.infrastructure.database.current_cutover_artifacts import (
    CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION,
    cutover_migration_entrypoint_grant_sql,
    cutover_migration_entrypoint_sql,
    revoke_operator_control_table_dml_sql,
)
from filomesa.infrastructure.database.current_operator_password_reset_artifacts import (
    OPERATOR_PASSWORD_RESET_FUNCTION,
    operator_password_reset_grant_sql,
    operator_password_reset_sql,
)
from filomesa.infrastructure.database.current_runtime_epoch_artifacts import (
    activate_runtime_write_epoch,
    active_epoch_identity_function_sql,
    active_epoch_readiness_function_sql,
    assert_protected_trigger_catalog,
    configure_database_roles,
    database_role_statements,
    epoch_function_sql,
    protected_trigger_catalog,
    trigger_name,
    trigger_statements,
)
from filomesa.infrastructure.database.current_setup_artifacts import (
    setup_claim_admission_entrypoint_grant_sql,
    setup_claim_admission_entrypoint_sql,
    setup_complete_entrypoint_drop_sql,
    setup_complete_entrypoint_grant_sql,
    setup_complete_entrypoint_sql,
)
from filomesa.infrastructure.database.runtime_write_contract import CONTROL_TABLES, PROTECTED_TABLE_OPERATIONS

__all__ = [
    "CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION",
    "OPERATOR_PASSWORD_RESET_FUNCTION",
    "PROTECTED_TABLE_OPERATIONS",
    "activate_runtime_write_epoch",
    "active_epoch_identity_function_sql",
    "active_epoch_readiness_function_sql",
    "assert_protected_trigger_catalog",
    "configure_database_roles",
    "cutover_migration_entrypoint_grant_sql",
    "cutover_migration_entrypoint_sql",
    "database_role_statements",
    "epoch_function_sql",
    "install_current_database_artifacts",
    "legacy_graph_validation_sql",
    "operator_password_reset_grant_sql",
    "operator_password_reset_sql",
    "protected_trigger_catalog",
    "revoke_operator_control_table_dml_sql",
    "settlement_backfill_sql",
    "setup_complete_entrypoint_grant_sql",
    "setup_claim_admission_entrypoint_grant_sql",
    "setup_complete_entrypoint_drop_sql",
    "setup_complete_entrypoint_sql",
    "setup_claim_admission_entrypoint_sql",
    "trigger_name",
    "trigger_statements",
]


def install_current_database_artifacts(conn: Connection) -> None:
    """Install all SQLModel-external artifacts required by the current database."""
    statements = (
        "CREATE EXTENSION IF NOT EXISTS pgcrypto",
        epoch_function_sql(),
        active_epoch_identity_function_sql(),
        active_epoch_readiness_function_sql(),
        cutover_migration_entrypoint_sql(),
        setup_complete_entrypoint_drop_sql(),
        setup_complete_entrypoint_sql(),
        setup_claim_admission_entrypoint_sql(),
        operator_password_reset_sql(),
        f"REVOKE ALL ON {', '.join(CONTROL_TABLES)} FROM PUBLIC",
    )
    for statement in statements:
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    for statement in trigger_statements():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    configure_database_roles(conn)
    for statement in cutover_migration_entrypoint_grant_sql():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    for statement in setup_complete_entrypoint_grant_sql():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    for statement in setup_claim_admission_entrypoint_grant_sql():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    for statement in operator_password_reset_grant_sql():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    for statement in revoke_operator_control_table_dml_sql():
        # lint: raw-sql-exempt - PostgreSQL extension, function, trigger, and role DDL is outside ORM metadata.
        conn.execute(text(statement))
    assert_protected_trigger_catalog(conn)
