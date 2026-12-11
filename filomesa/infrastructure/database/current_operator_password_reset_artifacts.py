"""Current operator password reset database artifacts."""

from __future__ import annotations

from filomesa.infrastructure.database.runtime_write_contract import OPERATOR_DATABASE_ROLE, RUNTIME_DATABASE_ROLE

OPERATOR_PASSWORD_RESET_FUNCTION = "operator_reset_user_password"
OPERATOR_PASSWORD_RESET_SIGNATURE = "varchar(64), text"
OPERATOR_PASSWORD_RESET_SEARCH_PATH = "search_path=pg_catalog, public"
# Tables the function writes; the operator role must hold no direct privilege on any of them.
OPERATOR_PASSWORD_RESET_TABLES = ("users", "local_credentials", "auth_sessions", "refresh_sessions", "api_keys")


def operator_password_reset_sql() -> str:
    """Return the SECURITY DEFINER function that resets one user's local password.

    The function replaces the local credential hash of the single user named by
    `p_username`, revokes every still-active auth and refresh session, and
    deactivates every API key of that user in the caller's transaction. These
    tables are outside the runtime epoch protected inventory, so the epoch
    triggers are neither changed nor bypassed.

    Returns one of: 'ok', 'user-not-found', 'credential-not-found'. No change is
    left behind for either non-'ok' result.
    """
    return f"""
        CREATE OR REPLACE FUNCTION {OPERATOR_PASSWORD_RESET_FUNCTION}(
            p_username varchar(64),
            p_password_hash text
        )
        RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $body$
        DECLARE
            target_user_id uuid;
            updated_count integer;
            effective_now timestamptz;
        BEGIN
            SELECT id INTO target_user_id FROM public.users WHERE username = p_username FOR UPDATE;
            IF target_user_id IS NULL THEN
                RETURN 'user-not-found';
            END IF;

            effective_now := clock_timestamp();
            UPDATE public.local_credentials
            SET password_hash = p_password_hash, password_changed_at = effective_now
            WHERE user_id = target_user_id;
            GET DIAGNOSTICS updated_count = ROW_COUNT;
            IF updated_count <> 1 THEN
                RETURN 'credential-not-found';
            END IF;

            UPDATE public.auth_sessions
            SET revoked_at = effective_now
            WHERE user_id = target_user_id AND revoked_at IS NULL;

            UPDATE public.refresh_sessions
            SET revoked_at = effective_now
            WHERE user_id = target_user_id AND revoked_at IS NULL;

            UPDATE public.api_keys
            SET is_active = false
            WHERE created_by = target_user_id AND is_active;

            RETURN 'ok';
        END;
        $body$;
    """


def operator_password_reset_grant_sql() -> tuple[str, ...]:
    """Grant EXECUTE only, never table DML, to the operator role."""
    return (
        f"REVOKE ALL ON FUNCTION {OPERATOR_PASSWORD_RESET_FUNCTION}({OPERATOR_PASSWORD_RESET_SIGNATURE}) "
        f"FROM PUBLIC, {RUNTIME_DATABASE_ROLE}",
        f"GRANT EXECUTE ON FUNCTION {OPERATOR_PASSWORD_RESET_FUNCTION}({OPERATOR_PASSWORD_RESET_SIGNATURE}) "
        f"TO {OPERATOR_DATABASE_ROLE}",
    )


__all__ = [
    "OPERATOR_PASSWORD_RESET_FUNCTION",
    "OPERATOR_PASSWORD_RESET_SEARCH_PATH",
    "OPERATOR_PASSWORD_RESET_SIGNATURE",
    "OPERATOR_PASSWORD_RESET_TABLES",
    "operator_password_reset_grant_sql",
    "operator_password_reset_sql",
]
