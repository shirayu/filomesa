"""Current database artifact repair CLI tests."""

from argparse import Namespace
from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migration_contracts import ArtifactRepairResult
from filomesa.presentation.cli.db import artifacts as command_module
from filomesa.presentation.cli.db.artifacts import RepairDatabaseArtifactsCommand
from filomesa.presentation.cli.main import CLI


def test_artifact_repair_command_is_registered() -> None:
    args = CLI().create_parser().parse_args(["db", "repair-artifacts", "--confirm-quiesced"])

    assert args.command == "db"
    assert args.db_command == "repair-artifacts"
    assert args.confirm_quiesced is True
    assert args.requires_database is True


def test_artifact_repair_command_prints_receipt_and_closes_manager(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    repair = AsyncMock(return_value=ArtifactRepairResult(current_revision="f2a6c9d1e4b7"))
    console = MagicMock()

    async def run_with_manager(
        database_url: str,
        operation: Callable[[MagicMock], Awaitable[ArtifactRepairResult]],
    ) -> ArtifactRepairResult:
        assert database_url == "postgresql+asyncpg://owner:secret@db/db"
        return await operation(manager)

    monkeypatch.setattr("filomesa.presentation.cli.db.migration.run_with_manager", run_with_manager)
    monkeypatch.setattr(
        "filomesa.infrastructure.database.migration_operations.repair_current_database_artifacts", repair
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = RepairDatabaseArtifactsCommand().handle(
        Namespace(database_url="postgresql+asyncpg://owner:secret@db/db", confirm_quiesced=True)
    )

    assert result is True
    repair.assert_awaited_once()
    repair_args = repair.await_args
    assert repair_args is not None
    assert repair_args.args[1].confirm_quiesced is True
    console.print_success.assert_called_once()


def test_artifact_repair_command_reports_failure_without_emitting_a_receipt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, "database is not current")
    console = MagicMock()

    async def run_with_manager(
        database_url: str,
        operation: Callable[[MagicMock], Awaitable[ArtifactRepairResult]],
    ) -> ArtifactRepairResult:
        del database_url, operation
        raise error

    monkeypatch.setattr("filomesa.presentation.cli.db.migration.run_with_manager", run_with_manager)
    monkeypatch.setattr(command_module, "rich_console", console)
    print_error = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.db.migration.print_operation_error", print_error)

    result = RepairDatabaseArtifactsCommand().handle(
        Namespace(database_url="postgresql+asyncpg://owner:secret@db/db", confirm_quiesced=True)
    )

    assert result is False
    console.print_success.assert_not_called()
    print_error.assert_called_once()
    assert print_error.call_args.args[0] is error
    assert print_error.call_args.kwargs["title"] == "Current Database Artifact Repair Failed"
