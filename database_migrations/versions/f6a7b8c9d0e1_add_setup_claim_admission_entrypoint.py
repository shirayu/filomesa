"""Add the pre-hash setup claim admission entrypoint."""

from collections.abc import Sequence

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Install the function used to reject invalid claims before password hashing."""
    # lint: raw-sql-exempt - Historical PostgreSQL function DDL must stay fixed to this revision.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION setup_claim_admission_entrypoint(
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
                OR claim_row.failed_attempts >= 5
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
    )
    # lint: raw-sql-exempt - Historical PostgreSQL function privilege DDL must stay fixed to this revision.
    op.execute("REVOKE ALL ON FUNCTION setup_claim_admission_entrypoint(integer, char(64)) FROM PUBLIC")
    # lint: raw-sql-exempt - Historical PostgreSQL function privilege DDL must stay fixed to this revision.
    op.execute("GRANT EXECUTE ON FUNCTION setup_claim_admission_entrypoint(integer, char(64)) TO filomesa_runtime")


def downgrade() -> None:
    """Remove the admission function when rolling back this revision."""
    # lint: raw-sql-exempt - Historical PostgreSQL function DDL must stay fixed to this revision.
    op.execute("DROP FUNCTION IF EXISTS public.setup_claim_admission_entrypoint(integer, char(64))")
