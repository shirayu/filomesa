"""Revoke API keys when the operator resets a password."""

from collections.abc import Sequence

from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: str | Sequence[str] | None = "d4e5f6a7b8c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Update the operator reset function without importing mutable artifacts."""
    # lint: raw-sql-exempt - Immutable revision SQL must not import mutable artifact builders.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION operator_reset_user_password(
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
    )


def downgrade() -> None:
    """No public downgrade workflow exists for retained database revisions."""
    raise NotImplementedError("Database revisions are forward-only")
