"""Tests for runtime database permission readiness."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.infrastructure.database.runtime_database_permissions import (
    RuntimeDatabasePermissionIssue,
    format_runtime_database_permission_failure,
    inspect_runtime_database_permissions,
    verify_runtime_database_permissions_for_manager,
)


def _connection_for_rows(rows: list[dict[str, object]]) -> MagicMock:
    connection = MagicMock()
    connection.execute.return_value.mappings.return_value = rows
    return connection


def test_runtime_permissions_accept_application_and_read_only_version_tables() -> None:
    connection = _connection_for_rows(
        [
            {
                "table_name": "alembic_version",
                "schema_usage": True,
                "can_select": True,
                "can_insert": False,
                "can_update": False,
                "can_delete": False,
            },
            {
                "table_name": "litellm_catalog_cache",
                "schema_usage": True,
                "can_select": True,
                "can_insert": True,
                "can_update": True,
                "can_delete": True,
            },
            {
                "table_name": "runtime_write_epochs",
                "schema_usage": True,
                "can_select": False,
                "can_insert": False,
                "can_update": False,
                "can_delete": False,
            },
        ]
    )

    report = inspect_runtime_database_permissions(connection)

    assert report.is_ready


def test_runtime_permissions_report_missing_schema_usage_and_stop_at_first_row() -> None:
    connection = _connection_for_rows(
        [
            {
                "table_name": "litellm_catalog_cache",
                "schema_usage": False,
                "can_select": True,
                "can_insert": True,
                "can_update": True,
                "can_delete": True,
            },
            {
                "table_name": "runtime_write_epochs",
                "schema_usage": True,
                "can_select": False,
                "can_insert": False,
                "can_update": False,
                "can_delete": False,
            },
        ]
    )

    report = inspect_runtime_database_permissions(connection)

    assert not report.is_ready
    assert report.issues == (RuntimeDatabasePermissionIssue(object_name="public", missing_privileges=("USAGE",)),)


def test_runtime_permissions_report_missing_application_table_grants() -> None:
    connection = _connection_for_rows(
        [
            {
                "table_name": "litellm_catalog_cache",
                "schema_usage": True,
                "can_select": False,
                "can_insert": False,
                "can_update": True,
                "can_delete": True,
            }
        ]
    )

    report = inspect_runtime_database_permissions(connection)

    assert not report.is_ready
    assert report.issues[0].object_name == "litellm_catalog_cache"
    assert report.issues[0].missing_privileges == ("SELECT", "INSERT")
    assert "task db:repair:artifacts" in format_runtime_database_permission_failure(report)


@pytest.mark.asyncio
async def test_verify_runtime_permissions_returns_when_contract_is_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = MagicMock()
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
        AsyncMock(return_value=MagicMock(is_ready=True)),
    )

    await verify_runtime_database_permissions_for_manager(manager)


@pytest.mark.asyncio
async def test_verify_runtime_permissions_raises_startup_safe_error_when_contract_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
        AsyncMock(
            return_value=MagicMock(
                is_ready=False,
                issues=(RuntimeDatabasePermissionIssue(object_name="messages", missing_privileges=("INSERT",)),),
            )
        ),
    )

    from filomesa.domain.errors.exceptions import AppException

    with pytest.raises(AppException) as exc_info:
        await verify_runtime_database_permissions_for_manager(manager)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "messages" in (exc_info.value.message or "")
