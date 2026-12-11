"""Independent contract checks for the setup completion SQL artifacts."""

from __future__ import annotations

from filomesa.domain.value_objects.setup_claim import SETUP_CLAIM_MAX_FAILED_ATTEMPTS
from filomesa.infrastructure.database.current_setup_artifacts import (
    SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION,
    SETUP_COMPLETE_ENTRYPOINT_SIGNATURE,
    setup_claim_admission_entrypoint_sql,
    setup_complete_entrypoint_drop_sql,
    setup_complete_entrypoint_sql,
)

_EXPECTED_ATTEMPT_LIMIT_CLAUSE = f"failed_attempts >= {SETUP_CLAIM_MAX_FAILED_ATTEMPTS}"


def test_sql_max_failed_attempts_matches_the_python_domain_constant() -> None:
    """The SQL body cannot import the Python constant; this pins them together.

    Deliberately breaking this (e.g. editing the SQL literal to a different
    number) must fail this test -- verified manually while authoring the
    entrypoint by temporarily setting the SQL literal to 4 and observing the
    assertion fail before restoring it to 5.
    """
    sql = setup_complete_entrypoint_sql()
    assert _EXPECTED_ATTEMPT_LIMIT_CLAUSE in sql


def test_sql_declares_all_three_closed_outcome_strings() -> None:
    sql = setup_complete_entrypoint_sql()
    for outcome in ("'ok'", "'claim-rejected'", "'installation-not-pending'"):
        assert outcome in sql


def test_completion_artifact_owns_admin_role_and_database_clock() -> None:
    sql = setup_complete_entrypoint_sql()

    assert SETUP_COMPLETE_ENTRYPOINT_SIGNATURE == "integer, char(64), varchar(64), text, text, text"
    assert "p_admin_role" not in sql
    assert "p_db_now" not in sql
    assert "CAST('ADMIN' AS userrole)" in sql
    assert "effective_now := clock_timestamp()" in sql


def test_setup_artifact_persists_the_admin_credential_separately() -> None:
    sql = setup_complete_entrypoint_sql()

    assert "id, username, email, role, is_active, token_version, created_at" in sql
    assert "INSERT INTO local_credentials (user_id, password_hash, password_changed_at)" in sql
    assert "hashed_password" not in sql


def test_setup_artifact_drops_the_previous_signature_before_replacement() -> None:
    assert setup_complete_entrypoint_drop_sql() == (
        "DROP FUNCTION IF EXISTS public.setup_complete_entrypoint(integer, char(64), varchar(64), text, text, text)"
    )


def test_admission_sql_checks_claim_and_commits_mismatch_attempts() -> None:
    sql = setup_claim_admission_entrypoint_sql()

    assert SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION == "setup_claim_admission_entrypoint"
    assert "failed_attempts >= 5" in sql
    assert "UPDATE setup_claims SET failed_attempts = failed_attempts + 1 WHERE id = 1" in sql
    assert "claim_row.expires_at <= effective_now" in sql
    assert "claim_row.token_digest <> p_token_digest" in sql
