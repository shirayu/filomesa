"""Current setup completion database artifacts."""

from __future__ import annotations

from filomesa.infrastructure.database.runtime_write_contract import RUNTIME_DATABASE_ROLE

SETUP_COMPLETE_ENTRYPOINT_FUNCTION = "setup_complete_entrypoint"
SETUP_COMPLETE_ENTRYPOINT_SIGNATURE = "integer, char(64), varchar(64), text, text, text"
SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION = "setup_claim_admission_entrypoint"
SETUP_CLAIM_ADMISSION_ENTRYPOINT_SIGNATURE = "integer, char(64)"

# Mirrors filomesa.domain.value_objects.setup_claim.SETUP_CLAIM_MAX_FAILED_ATTEMPTS; this
# SQL body cannot import the Python constant, so tests assert the two stay equal.
_MAX_FAILED_ATTEMPTS = 5


def setup_complete_entrypoint_sql() -> str:
    """Return the SECURITY DEFINER function that atomically completes setup.

    Validates the presented claim generation/digest against the singleton
    `setup_claims` row, records a failed attempt on any mismatch, inserts the
    initial admin with an already-hashed password, marks the claim CONSUMED,
    and flips `installation_state` from PENDING to COMPLETED -- all inside one
    server-owned transaction that the runtime role can invoke without direct
    DML on either control table.

    Returns one of: 'ok', 'claim-rejected', 'installation-not-pending'. The
    caller maps every non-'ok' result to the same public safe error code.
    """

    return f"""
        CREATE OR REPLACE FUNCTION {SETUP_COMPLETE_ENTRYPOINT_FUNCTION}(
            p_expected_generation integer,
            p_token_digest char(64),
            p_admin_username varchar(64),
            p_admin_email text,
            p_admin_password_hash text,
            p_new_user_id text
        )
        RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $body$
        DECLARE
            claim_row record;
            installation_row record;
            updated_count integer;
            effective_now timestamptz;
        BEGIN
            SELECT * INTO installation_row FROM installation_state WHERE id = 1 FOR UPDATE;
            IF installation_row IS NULL OR installation_row.status <> 'PENDING' THEN
                RETURN 'installation-not-pending';
            END IF;

            SELECT * INTO claim_row FROM setup_claims WHERE id = 1 FOR UPDATE;
            IF claim_row IS NULL OR claim_row.generation <> p_expected_generation THEN
                RETURN 'claim-rejected';
            END IF;
            effective_now := clock_timestamp();
            IF claim_row.status <> 'ACTIVE'
                OR claim_row.expires_at <= effective_now
                OR claim_row.failed_attempts >= {_MAX_FAILED_ATTEMPTS}
            THEN
                RETURN 'claim-rejected';
            END IF;
            IF claim_row.token_digest <> p_token_digest THEN
                UPDATE setup_claims SET failed_attempts = failed_attempts + 1 WHERE id = 1;
                RETURN 'claim-rejected';
            END IF;

            INSERT INTO users (
                id, username, email, role, is_active, token_version, created_at
            )
            VALUES (
                CAST(p_new_user_id AS uuid), p_admin_username, p_admin_email,
                CAST('ADMIN' AS userrole), true, 0, effective_now
            );

            INSERT INTO local_credentials (user_id, password_hash, password_changed_at)
            VALUES (CAST(p_new_user_id AS uuid), p_admin_password_hash, effective_now);

            UPDATE setup_claims
            SET status = 'CONSUMED', consumed_at = effective_now
            WHERE id = 1;

            UPDATE installation_state
            SET status = 'COMPLETED', completed_at = effective_now
            WHERE id = 1 AND status = 'PENDING';
            GET DIAGNOSTICS updated_count = ROW_COUNT;
            IF updated_count <> 1 THEN
                RETURN 'installation-not-pending';
            END IF;

            RETURN 'ok';
        END;
        $body$;
    """


def setup_claim_admission_entrypoint_sql() -> str:
    """Return the SECURITY DEFINER function that admits setup claims before hashing."""
    return f"""
        CREATE OR REPLACE FUNCTION {SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION}(
            p_expected_generation integer,
            p_token_digest char(64)
        )
        RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $body$
        DECLARE
            claim_row record;
            installation_row record;
            effective_now timestamptz;
        BEGIN
            SELECT * INTO installation_row FROM installation_state WHERE id = 1 FOR UPDATE;
            IF installation_row IS NULL OR installation_row.status <> 'PENDING' THEN
                RETURN 'installation-not-pending';
            END IF;

            SELECT * INTO claim_row FROM setup_claims WHERE id = 1 FOR UPDATE;
            IF claim_row IS NULL OR claim_row.generation <> p_expected_generation THEN
                RETURN 'claim-rejected';
            END IF;
            effective_now := clock_timestamp();
            IF claim_row.status <> 'ACTIVE'
                OR claim_row.expires_at <= effective_now
                OR claim_row.failed_attempts >= {_MAX_FAILED_ATTEMPTS}
            THEN
                RETURN 'claim-rejected';
            END IF;
            IF claim_row.token_digest <> p_token_digest THEN
                UPDATE setup_claims SET failed_attempts = failed_attempts + 1 WHERE id = 1;
                RETURN 'claim-rejected';
            END IF;

            RETURN 'ok';
        END;
        $body$;
    """


def setup_complete_entrypoint_drop_sql() -> str:
    """Return the drop statement needed before replacing parameter names."""
    return f"DROP FUNCTION IF EXISTS public.{SETUP_COMPLETE_ENTRYPOINT_FUNCTION}({SETUP_COMPLETE_ENTRYPOINT_SIGNATURE})"


def setup_complete_entrypoint_grant_sql() -> tuple[str, ...]:
    """Grant EXECUTE only, never DML, on the entrypoint to the runtime role."""
    return (
        f"REVOKE ALL ON FUNCTION {SETUP_COMPLETE_ENTRYPOINT_FUNCTION}("
        f"{SETUP_COMPLETE_ENTRYPOINT_SIGNATURE}) FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION {SETUP_COMPLETE_ENTRYPOINT_FUNCTION}("
        f"{SETUP_COMPLETE_ENTRYPOINT_SIGNATURE}) TO {RUNTIME_DATABASE_ROLE}",
    )


def setup_claim_admission_entrypoint_grant_sql() -> tuple[str, ...]:
    """Grant EXECUTE only, never DML, on the admission entrypoint to runtime."""
    return (
        (
            f"REVOKE ALL ON FUNCTION {SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION}("
            f"{SETUP_CLAIM_ADMISSION_ENTRYPOINT_SIGNATURE}) FROM PUBLIC"
        ),
        (
            f"GRANT EXECUTE ON FUNCTION {SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION}("
            f"{SETUP_CLAIM_ADMISSION_ENTRYPOINT_SIGNATURE}) TO {RUNTIME_DATABASE_ROLE}"
        ),
    )


__all__ = [
    "SETUP_COMPLETE_ENTRYPOINT_FUNCTION",
    "SETUP_COMPLETE_ENTRYPOINT_SIGNATURE",
    "SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION",
    "SETUP_CLAIM_ADMISSION_ENTRYPOINT_SIGNATURE",
    "setup_claim_admission_entrypoint_grant_sql",
    "setup_claim_admission_entrypoint_sql",
    "setup_complete_entrypoint_grant_sql",
    "setup_complete_entrypoint_drop_sql",
    "setup_complete_entrypoint_sql",
]
