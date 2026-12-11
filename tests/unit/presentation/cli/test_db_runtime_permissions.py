"""Runtime database permission CLI tests."""

import importlib
from argparse import Namespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.infrastructure.database.runtime_database_permissions import (
    RuntimeDatabasePermissionIssue,
    RuntimeDatabasePermissionReport,
)
from filomesa.presentation.cli.db import runtime_permissions as command_module
from filomesa.presentation.cli.db.runtime_permissions import RuntimePermissionsCommand
from filomesa.presentation.cli.main import CLI


def _report(*issues: RuntimeDatabasePermissionIssue) -> RuntimeDatabasePermissionReport:
    return RuntimeDatabasePermissionReport(issues=issues)


def test_runtime_permissions_command_is_registered() -> None:
    args = CLI().create_parser().parse_args(["db", "runtime-permissions"])

    assert args.command == "db"
    assert args.db_command == "runtime-permissions"
    assert args.requires_database is True


def test_runtime_permissions_command_checks_runtime_url_and_closes_manager(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    manager.close = AsyncMock()
    check = AsyncMock(return_value=_report())
    console = MagicMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=manager),
    )
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_database_permissions.check_runtime_database_permissions_for_manager",
        check,
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = RuntimePermissionsCommand().handle(
        Namespace(database_url="postgresql+asyncpg://runtime:secret@db/filomesa")
    )

    assert result is True
    check.assert_awaited_once_with(manager)
    manager.close.assert_awaited_once()
    console.print_success.assert_called_once()


def test_runtime_permissions_command_prints_repair_guidance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    manager.close = AsyncMock()
    report = _report(
        RuntimeDatabasePermissionIssue(
            object_name="litellm_catalog_cache",
            missing_privileges=("SELECT", "INSERT"),
        )
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=manager),
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.runtime_database_permissions"),
        "check_runtime_database_permissions_for_manager",
        AsyncMock(return_value=report),
    )
    console = MagicMock()
    monkeypatch.setattr(command_module, "rich_console", console)

    result = RuntimePermissionsCommand().handle(Namespace(database_url="postgresql+asyncpg://runtime@db/db"))

    assert result is False
    message = console.print_error.call_args.args[0]
    assert "litellm_catalog_cache" in message
    assert "task db:repair:artifacts" in message
    manager.close.assert_awaited_once()
