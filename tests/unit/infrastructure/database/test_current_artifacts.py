"""Tests for current database artifact provisioning."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database import current_artifacts
from filomesa.infrastructure.database.runtime_write_contract import runtime_write_epoch_from_token

PROTECTED_TABLE_OPERATIONS_FIXTURE = Path("tests/fixtures/chat_runtime/protected-table-operations.json")


def test_protected_trigger_inventory_matches_independent_fixture() -> None:
    fixture = json.loads(PROTECTED_TABLE_OPERATIONS_FIXTURE.read_text(encoding="utf-8"))
    expected = {(row["table"], operation) for row in fixture["protected_tables"] for operation in row["operations"]}

    assert current_artifacts.PROTECTED_TABLE_OPERATIONS == expected
    assert len(current_artifacts.PROTECTED_TABLE_OPERATIONS) == 18


def test_install_current_artifacts_installs_functions_triggers_grants(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = MagicMock()
    monkeypatch.setattr(current_artifacts, "assert_protected_trigger_catalog", MagicMock())

    current_artifacts.install_current_database_artifacts(conn)

    sql = "\n".join(str(call.args[0]) for call in conn.execute.call_args_list)
    assert "CREATE EXTENSION IF NOT EXISTS pgcrypto" in sql
    assert "CREATE OR REPLACE FUNCTION enforce_runtime_write_epoch()" in sql
    assert "CREATE OR REPLACE FUNCTION current_runtime_write_epoch_id()" in sql
    assert "CREATE OR REPLACE FUNCTION current_runtime_write_epoch_readiness()" in sql
    assert "CREATE OR REPLACE FUNCTION cutover_migrate_entrypoint(" in sql
    assert "SECURITY DEFINER" in sql
    assert "current_setting('app.runtime_write_epoch_token', true)" in sql
    assert "database capability roles must be provisioned before current artifacts" in sql
    assert "GRANT EXECUTE ON FUNCTION current_runtime_write_epoch_readiness()" in sql
    assert "GRANT EXECUTE ON FUNCTION cutover_migrate_entrypoint(" in sql
    assert "REVOKE INSERT, UPDATE, DELETE ON runtime_write_epochs FROM filomesa_operator" in sql
    assert "CREATE OR REPLACE FUNCTION operator_reset_user_password(" in sql
    assert "UPDATE public.api_keys" in sql
    assert "UPDATE public.api_keys" in sql
    assert "REVOKE ALL ON FUNCTION operator_reset_user_password(varchar(64), text) FROM PUBLIC, filomesa_runtime" in sql
    assert "GRANT EXECUTE ON FUNCTION operator_reset_user_password(varchar(64), text) TO filomesa_operator" in sql

    for table, operation in current_artifacts.PROTECTED_TABLE_OPERATIONS:
        trigger = current_artifacts.trigger_name(table, operation)
        assert f"CREATE TRIGGER {trigger}" in sql
        assert f"BEFORE {operation} ON {table}" in sql


def test_catalog_comparison_rejects_missing_trigger() -> None:
    conn = MagicMock()
    installed = [
        (table, current_artifacts.trigger_name(table, operation), operation)
        for table, operation in current_artifacts.PROTECTED_TABLE_OPERATIONS
    ]
    conn.execute.return_value = installed[:-1]

    with pytest.raises(AppException, match="Protected trigger catalog mismatch"):
        current_artifacts.assert_protected_trigger_catalog(conn)


def test_epoch_activation_persists_digest_without_raw_token() -> None:
    conn = MagicMock()
    conn.execute.return_value.scalar_one_or_none.return_value = None
    token = SecretStr("test-runtime-write-token-000000000000000000000")
    epoch = runtime_write_epoch_from_token(
        token=token,
        release_identity="release-a",
        release_generation=1,
    )

    current_artifacts.activate_runtime_write_epoch(conn, epoch=epoch, expected_active_epoch_id=None)

    sql_and_parameters: list[tuple[str, object]] = []
    for call in conn.execute.call_args_list:
        parameters: object = call.args[1] if len(call.args) > 1 else {}
        sql_and_parameters.append((str(call.args[0]), parameters))
    rendered_calls = repr(sql_and_parameters)
    assert token.get_secret_value() not in rendered_calls
    assert epoch.token_digest in rendered_calls
    assert "INSERT INTO runtime_write_epochs" in rendered_calls


def test_epoch_activation_rejects_stale_expected_identity_without_write() -> None:
    conn = MagicMock()
    conn.execute.return_value.scalar_one_or_none.return_value = uuid.uuid4()
    epoch = runtime_write_epoch_from_token(
        token=SecretStr("test-runtime-write-token-000000000000000000000"),
        release_identity="release-a",
        release_generation=1,
    )

    with pytest.raises(AppException, match="Active runtime write epoch changed"):
        current_artifacts.activate_runtime_write_epoch(conn, epoch=epoch, expected_active_epoch_id=uuid.uuid4())

    assert conn.execute.call_count == 1
