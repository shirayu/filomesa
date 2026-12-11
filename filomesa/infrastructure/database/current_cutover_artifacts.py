"""Current ordered cutover database artifacts."""

from __future__ import annotations

from filomesa.infrastructure.database.current_backfill_artifacts import (
    legacy_graph_validation_sql,
    settlement_backfill_sql,
)
from filomesa.infrastructure.database.current_runtime_epoch_artifacts import trigger_statements
from filomesa.infrastructure.database.runtime_write_contract import OPERATOR_DATABASE_ROLE

CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION = "cutover_migrate_entrypoint"


def cutover_migration_entrypoint_sql() -> str:
    """Return the exact SECURITY DEFINER function for the ordered cutover MIGRATE transition."""
    trigger_block = ";\n            ".join(trigger_statements())
    return f"""
        CREATE OR REPLACE FUNCTION {CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION}(
            p_nonce varchar(160),
            p_cutover_id uuid,
            p_environment_identity varchar(160),
            p_deployment_identity varchar(160),
            p_migration_identity varchar(160),
            p_schema_identity varchar(160),
            p_artifact_digest char(64),
            p_db_now timestamptz,
            p_epoch_id uuid,
            p_token_digest char(64),
            p_release_identity varchar(160),
            p_release_generation integer
        )
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $body$
        DECLARE
            consumed_count integer;
            active_epoch_id uuid;
        BEGIN
            UPDATE runtime_preflight_artifacts
            SET consumed_at = p_db_now
            WHERE nonce = p_nonce
              AND cutover_id = p_cutover_id
              AND environment_identity = p_environment_identity
              AND deployment_identity = p_deployment_identity
              AND migration_identity = p_migration_identity
              AND schema_identity = p_schema_identity
              AND artifact_digest = p_artifact_digest
              AND expires_at > p_db_now
              AND consumed_at IS NULL;
            GET DIAGNOSTICS consumed_count = ROW_COUNT;
            IF consumed_count <> 1 THEN
                RETURN false;
            END IF;

            {legacy_graph_validation_sql()}

            {settlement_backfill_sql()};

            {trigger_block};

            SELECT id INTO active_epoch_id FROM runtime_write_epochs WHERE active FOR UPDATE;
            IF active_epoch_id IS NOT NULL THEN
                UPDATE runtime_write_epochs
                SET active = false, retired_at = now()
                WHERE id = active_epoch_id AND active;
            END IF;
            INSERT INTO runtime_write_epochs (
                id, token_digest, release_identity, release_generation,
                active, activated_at, created_at
            )
            VALUES (
                p_epoch_id, p_token_digest, p_release_identity, p_release_generation,
                true, now(), now()
            );

            RETURN true;
        END;
        $body$;
    """


def cutover_migration_entrypoint_grant_sql() -> tuple[str, ...]:
    """Grant EXECUTE only, never DML, on the entrypoint to the operator role."""
    return (
        f"REVOKE ALL ON FUNCTION {CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION}("
        "varchar(160), uuid, varchar(160), varchar(160), varchar(160), varchar(160), "
        "char(64), timestamptz, uuid, char(64), varchar(160), integer"
        ") FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION}("
        "varchar(160), uuid, varchar(160), varchar(160), varchar(160), varchar(160), "
        "char(64), timestamptz, uuid, char(64), varchar(160), integer"
        f") TO {OPERATOR_DATABASE_ROLE}",
    )


def revoke_operator_control_table_dml_sql() -> tuple[str, ...]:
    """Narrow operator to read-only plus entrypoint EXECUTE for epoch activation."""
    return ("REVOKE INSERT, UPDATE, DELETE ON runtime_write_epochs FROM " + OPERATOR_DATABASE_ROLE,)
