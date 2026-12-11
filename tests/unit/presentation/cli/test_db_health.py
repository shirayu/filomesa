"""Tests for database health CLI command."""

import argparse
from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.schema_verification import SchemaDrift
from filomesa.presentation.cli.db.health import HealthCommand


@contextmanager
def _status_context(_: str):
    yield None


def _build_args() -> argparse.Namespace:
    return argparse.Namespace(database_url="postgresql+asyncpg://filomesa:password@localhost:5432/filomesa")


def _mock_manager(health_ok: bool, has_drift: bool, *, migration_current: bool = True) -> MagicMock:
    mgr = MagicMock()
    mgr.check_database_health = AsyncMock(return_value=health_ok)
    drift = SchemaDrift(missing_tables=["t1"] if has_drift else [])
    mgr.check_schema = AsyncMock(return_value=drift)
    status = MigrationHeadStatus.CURRENT if migration_current else MigrationHeadStatus.UNVERSIONED
    mgr.check_migration_head = AsyncMock(
        return_value=DatabaseMigrationState(
            status=status,
            expected_head="f2a6c9d1e4b7",
            current_revisions=("f2a6c9d1e4b7",) if migration_current else (),
        )
    )
    return mgr


def _patch(monkeypatch: pytest.MonkeyPatch, mgr: MagicMock) -> MagicMock:
    import filomesa.infrastructure.database.connection as connection
    import filomesa.infrastructure.database.provisioning as migration

    monkeypatch.setattr(connection, "DatabaseManager", MagicMock())
    monkeypatch.setattr(migration, "create_database_provisioning_manager", MagicMock(return_value=mgr))

    mock_console = MagicMock()
    mock_console.status = _status_context
    monkeypatch.setattr("filomesa.presentation.cli.db.health.rich_console", mock_console)
    return mock_console


def test_health_command_success(monkeypatch: pytest.MonkeyPatch) -> None:
    mgr = _mock_manager(health_ok=True, has_drift=False)
    mock_console = _patch(monkeypatch, mgr)

    result = HealthCommand().handle(_build_args())

    assert result is True
    mgr.check_database_health.assert_awaited_once()
    mgr.check_schema.assert_awaited_once()
    mock_console.print_success.assert_called_once()
    mock_console.print_error.assert_not_called()


def test_health_command_failure_health(monkeypatch: pytest.MonkeyPatch) -> None:
    mgr = _mock_manager(health_ok=False, has_drift=False)
    mock_console = _patch(monkeypatch, mgr)

    result = HealthCommand().handle(_build_args())

    assert result is False
    mock_console.print_error.assert_called_once()
    mock_console.print_success.assert_not_called()


def test_health_command_failure_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    mgr = _mock_manager(health_ok=True, has_drift=True)
    mock_console = _patch(monkeypatch, mgr)

    result = HealthCommand().handle(_build_args())

    assert result is False
    mock_console.print_error.assert_called_once()
    mock_console.print_success.assert_not_called()
    assert "current provisioning path" in mock_console.print_error.call_args.args[0]
    assert "`task db:setup:database`" in mock_console.print_error.call_args.args[0]
    assert (
        "Expected database baseline: current SQLModel metadata and current database artifacts."
        in mock_console.print_error.call_args.args[0]
    )


def test_health_command_failure_both(monkeypatch: pytest.MonkeyPatch) -> None:
    mgr = _mock_manager(health_ok=False, has_drift=True)
    mock_console = _patch(monkeypatch, mgr)

    result = HealthCommand().handle(_build_args())

    assert result is False
    mock_console.print_error.assert_called_once()
    mock_console.print_success.assert_not_called()


def test_health_command_failure_migration_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    mgr = _mock_manager(health_ok=True, has_drift=False, migration_current=False)
    mock_console = _patch(monkeypatch, mgr)

    result = HealthCommand().handle(_build_args())

    assert result is False
    assert "Status: unversioned" in mock_console.print_error.call_args.args[0]
