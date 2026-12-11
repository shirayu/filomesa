"""Database migration CLI contract tests."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel, ValidationError

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migration_operations import (
    MigrationApplyResult,
    MigrationPlanResult,
)
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.cli.db import migration as migration_module
from filomesa.presentation.cli.db.migration import (
    ApplyMigrationCommand,
    PlanMigrationCommand,
    _print_operation_error,
    _resolve_migration_database_url,
    print_operation_error,
    run_with_manager,
)
from filomesa.presentation.cli.main import CLI

_HEAD = "f2a6c9d1e4b7"
_OLDER = "20260801_0001"
_DATABASE_URL = "postgresql+asyncpg://provisioning@example.invalid/database"

# Operator-facing failure titles are duplicated here on purpose: the CLI panel
# title is an operator contract, so the expectation must not be imported from
# the module under test.
_PLAN_FAILURE_TITLE = "Database Migration Plan Failed"
_APPLY_FAILURE_TITLE = "Database Migration Apply Failed"

_PLAN_RESULT = MigrationPlanResult(
    current_revision=_OLDER,
    target_head=_HEAD,
    pending_revisions=(_HEAD,),
)
_APPLY_RESULT = MigrationApplyResult(
    previous_revision=_OLDER,
    applied_revisions=(_HEAD,),
    current_revision=_HEAD,
)


def _operator_args(**overrides: object) -> argparse.Namespace:
    return argparse.Namespace(database_url=_DATABASE_URL, **overrides)


def _validation_error() -> ValidationError:
    class _Confirmation(BaseModel):
        confirm: bool

    try:
        _Confirmation.model_validate({"confirm": "not-a-bool"})
    except ValidationError as error:
        return error
    raise AssertionError("expected the probe model to reject a non-boolean confirmation")


# Each row pairs an operator command with the migration operation it must delegate
# to and the receipt model that operation resolves to.
_COMMAND_CASES: list[tuple[str, type[BaseCommand], argparse.Namespace, str, BaseModel]] = [
    ("migrate-plan", PlanMigrationCommand, _operator_args(), "plan_database_migration", _PLAN_RESULT),
    (
        "migrate-apply",
        ApplyMigrationCommand,
        _operator_args(confirm_quiesced=True),
        "apply_database_migration",
        _APPLY_RESULT,
    ),
]

_FAILURE_TITLE_CASES: list[tuple[str, type[BaseCommand], argparse.Namespace, str, str]] = [
    ("migrate-plan", PlanMigrationCommand, _operator_args(), "plan_database_migration", _PLAN_FAILURE_TITLE),
    (
        "migrate-apply",
        ApplyMigrationCommand,
        _operator_args(confirm_quiesced=False),
        "apply_database_migration",
        _APPLY_FAILURE_TITLE,
    ),
]


@pytest.mark.parametrize(
    ("argv", "group_command", "leaf_command", "confirmation_name"),
    [
        (["db", "migrate", "plan"], "migrate", "plan", None),
        (
            ["db", "migrate", "apply", "--confirm-quiesced"],
            "migrate",
            "apply",
            "confirm_quiesced",
        ),
    ],
)
def test_database_migration_parser_exposes_documented_operator_surface(
    argv: list[str],
    group_command: str,
    leaf_command: str,
    confirmation_name: str | None,
) -> None:
    args = CLI().create_parser().parse_args(argv)

    assert args.command == "db"
    assert args.db_command == group_command
    assert getattr(args, f"{group_command}_command") == leaf_command
    assert args.requires_database is False
    if confirmation_name is not None:
        assert getattr(args, confirmation_name) is True


def test_database_migration_parser_rejects_removed_baseline_surface() -> None:
    with pytest.raises(SystemExit):
        CLI().create_parser().parse_args(["db", "baseline", "check"])


@pytest.mark.parametrize(
    ("command_type", "args", "operation_name", "result"),
    [pytest.param(*case[1:], id=case[0]) for case in _COMMAND_CASES],
)
def test_migration_command_prints_receipt_json_and_closes_the_manager(
    command_type: type[BaseCommand],
    args: argparse.Namespace,
    operation_name: str,
    result: BaseModel,
) -> None:
    """Each operator command reports the receipt as JSON and releases the connection."""
    db_manager = MagicMock()
    db_manager.close = AsyncMock()

    with (
        patch(
            f"filomesa.infrastructure.database.migration_operations.{operation_name}",
            new=AsyncMock(return_value=result),
        ) as operation,
        patch(
            "filomesa.infrastructure.database.connection.DatabaseManager",
            return_value=db_manager,
        ) as manager_factory,
        patch("filomesa.presentation.cli.db.migration.rich_console.print_plain") as print_plain,
    ):
        assert command_type().handle(args) is True

    manager_factory.assert_called_once_with(_DATABASE_URL)
    assert operation.await_args is not None
    assert operation.await_args.args[0] is db_manager
    db_manager.close.assert_awaited_once()
    print_plain.assert_called_once_with(result.model_dump_json())


@pytest.mark.parametrize(
    ("command_type", "args", "operation_name", "failure_title"),
    [pytest.param(*case[1:], id=case[0]) for case in _FAILURE_TITLE_CASES],
)
@pytest.mark.parametrize("error_kind", ["app-exception", "validation-error"])
def test_migration_command_reports_failure_without_emitting_a_receipt(
    command_type: type[BaseCommand],
    args: argparse.Namespace,
    operation_name: str,
    failure_title: str,
    error_kind: str,
) -> None:
    """A failed operation returns False, keeps the operator title, and prints no JSON."""
    error: Exception = (
        AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, "database is not quiesced")
        if error_kind == "app-exception"
        else _validation_error()
    )
    db_manager = MagicMock()
    db_manager.close = AsyncMock()

    with (
        patch(
            f"filomesa.infrastructure.database.migration_operations.{operation_name}",
            new=AsyncMock(side_effect=error),
        ),
        patch(
            "filomesa.infrastructure.database.connection.DatabaseManager",
            return_value=db_manager,
        ),
        patch("filomesa.presentation.cli.db.migration.rich_console.print_plain") as print_plain,
        patch("filomesa.presentation.cli.db.migration._print_operation_error") as print_error,
    ):
        assert command_type().handle(args) is False

    print_plain.assert_not_called()
    db_manager.close.assert_awaited_once()
    print_error.assert_called_once()
    assert print_error.call_args.args[0] is error
    assert print_error.call_args.kwargs["title"] == failure_title


def test_print_operation_error_routes_app_exceptions_through_the_cli_error_panel() -> None:
    error = AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, "database is not quiesced")

    with (
        patch("filomesa.presentation.cli.db.migration.print_cli_error") as print_cli_error,
        patch("filomesa.presentation.cli.db.migration.rich_console.print_error") as print_error,
    ):
        _print_operation_error(error, title=_APPLY_FAILURE_TITLE)

    print_cli_error.assert_called_once_with(error, title=_APPLY_FAILURE_TITLE)
    print_error.assert_not_called()


def test_print_operation_error_renders_validation_errors_as_plain_text() -> None:
    error = _validation_error()

    with (
        patch("filomesa.presentation.cli.db.migration.print_cli_error") as print_cli_error,
        patch("filomesa.presentation.cli.db.migration.rich_console.print_error") as print_error,
    ):
        _print_operation_error(error, title=_APPLY_FAILURE_TITLE)

    print_cli_error.assert_not_called()
    print_error.assert_called_once_with(str(error), title=_APPLY_FAILURE_TITLE)


def test_migration_apply_cli_passes_explicit_quiesced_confirmation() -> None:
    args = _operator_args(confirm_quiesced=True)

    with (
        patch(
            "filomesa.infrastructure.database.migration_operations.apply_database_migration",
            new=AsyncMock(return_value=_APPLY_RESULT),
        ) as apply,
        patch("filomesa.presentation.cli.db.migration.rich_console.print_plain") as print_plain,
    ):
        assert ApplyMigrationCommand().handle(args) is True

    assert apply.await_args is not None
    request = apply.await_args.args[1]
    assert request.confirm_quiesced is True
    print_plain.assert_called_once_with(_APPLY_RESULT.model_dump_json())


def test_confirmation_flags_reach_the_migration_operations_as_given() -> None:
    """Unconfirmed operator flags must travel to the operation rather than being defaulted."""
    unconfirmed: list[tuple[type[BaseCommand], argparse.Namespace, str, str]] = [
        (
            ApplyMigrationCommand,
            _operator_args(confirm_quiesced=False),
            "apply_database_migration",
            "confirm_quiesced",
        ),
    ]

    for command_type, args, operation_name, confirmation_name in unconfirmed:
        result: Any = _APPLY_RESULT
        with (
            patch(
                f"filomesa.infrastructure.database.migration_operations.{operation_name}",
                new=AsyncMock(return_value=result),
            ) as operation,
            patch("filomesa.presentation.cli.db.migration.rich_console.print_plain"),
        ):
            assert command_type().handle(args) is True

        assert operation.await_args is not None
        assert getattr(operation.await_args.args[1], confirmation_name) is False


@pytest.mark.asyncio
async def test_run_with_manager_public_wrapper_closes_the_manager() -> None:
    """The public alias must delegate to the same managed-connection lifecycle as `_run_with_manager`."""
    db_manager = MagicMock()
    db_manager.close = AsyncMock()

    async def operation(manager: DatabaseManager) -> str:
        assert manager is db_manager
        return "ok"

    with patch(
        "filomesa.infrastructure.database.connection.DatabaseManager",
        return_value=db_manager,
    ) as manager_factory:
        result = await run_with_manager(_DATABASE_URL, operation)

    assert result == "ok"
    manager_factory.assert_called_once_with(_DATABASE_URL)
    db_manager.close.assert_awaited_once()


def test_print_operation_error_public_wrapper_routes_app_exceptions() -> None:
    """The public alias must delegate to the same routing as `_print_operation_error`."""
    error = AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, "database is not quiesced")

    with (
        patch("filomesa.presentation.cli.db.migration.print_cli_error") as print_cli_error,
        patch("filomesa.presentation.cli.db.migration.rich_console.print_error") as print_error,
    ):
        print_operation_error(error, title=_APPLY_FAILURE_TITLE)

    print_cli_error.assert_called_once_with(error, title=_APPLY_FAILURE_TITLE)
    print_error.assert_not_called()


@pytest.mark.parametrize("command_type", [PlanMigrationCommand, ApplyMigrationCommand])
def test_migrate_parser_accepts_positional_url_and_database_url_file(command_type: type[BaseCommand]) -> None:
    """`migrate plan`/`apply` accept the same explicit URL sources as `db provision`."""
    parser = argparse.ArgumentParser()
    command_type().add_arguments(parser)

    positional_args = parser.parse_args([_DATABASE_URL])
    assert positional_args.database_url == _DATABASE_URL
    assert positional_args.database_url_file is None

    file_args = parser.parse_args(["--database-url-file", "url-file"])
    assert file_args.database_url is None
    assert file_args.database_url_file == Path("url-file")


@pytest.mark.parametrize("command_type", [PlanMigrationCommand, ApplyMigrationCommand])
def test_migrate_command_requires_database_is_false(command_type: type[BaseCommand]) -> None:
    """`requires_database = False` is required so `CLI.run()` no longer forces env-only resolution."""
    assert command_type().requires_database is False


def test_migration_database_url_resolver_reads_owner_only_file(tmp_path: Path) -> None:
    """Regression: before this fix, `migrate plan`/`apply` had no way to receive a URL via file."""
    database_url_file = tmp_path / "database-url"
    database_url_file.write_text(_DATABASE_URL, encoding="utf-8")
    database_url_file.chmod(0o600)

    resolved = _resolve_migration_database_url(argparse.Namespace(database_url_file=database_url_file))

    assert resolved == _DATABASE_URL


def test_migration_database_url_resolver_prefers_explicit_positional_argument() -> None:
    resolved = _resolve_migration_database_url(argparse.Namespace(database_url=_DATABASE_URL))

    assert resolved == _DATABASE_URL


def test_migration_database_url_resolver_rejects_ambiguous_explicit_sources(tmp_path: Path) -> None:
    console = MagicMock()
    with patch.object(migration_module, "rich_console", console):
        resolved = _resolve_migration_database_url(
            argparse.Namespace(database_url=_DATABASE_URL, database_url_file=tmp_path / "url")
        )

    assert resolved is None
    console.print_error.assert_called_once()


def test_migration_database_url_resolver_hides_file_read_error() -> None:
    console = MagicMock()

    def _raise_unreadable(*_args: object, **_kwargs: object) -> str:
        raise AppException(DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED, "unreadable")

    with (
        patch.object(migration_module, "rich_console", console),
        patch.object(migration_module, "read_owner_only_value", _raise_unreadable),
    ):
        resolved = _resolve_migration_database_url(argparse.Namespace(database_url_file=Path("url")))

    assert resolved is None
    console.print_error.assert_called_once()


def test_migration_database_url_resolver_falls_back_to_bootstrap_settings_when_no_explicit_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing FILOMESA_DATABASE_URL/operator-config resolution must keep working for `task db:upgrade`."""
    monkeypatch.setenv("FILOMESA_DATABASE_URL", _DATABASE_URL)

    resolved = _resolve_migration_database_url(argparse.Namespace())

    assert resolved == _DATABASE_URL


def test_migration_database_url_resolver_reports_invalid_operator_config_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A group/world-readable URL file must surface as the operator config error, not a crash."""
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    insecure_url_file = tmp_path / "insecure-database-url"
    insecure_url_file.write_text(_DATABASE_URL, encoding="utf-8")
    insecure_url_file.chmod(0o644)
    monkeypatch.setenv("FILOMESA_DATABASE_URL_FILE", str(insecure_url_file))
    console = MagicMock()

    with patch.object(migration_module, "rich_console", console):
        resolved = _resolve_migration_database_url(argparse.Namespace())

    assert resolved is None
    console.print_error.assert_called_once()
    assert console.print_error.call_args.kwargs["title"] == "Configuration Error"


def test_migration_database_url_resolver_reports_missing_bootstrap_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    monkeypatch.delenv("FILOMESA_DATABASE_URL_FILE", raising=False)
    monkeypatch.delenv("FILOMESA_BOOTSTRAP_CONFIG_FILE", raising=False)
    console = MagicMock()

    with patch.object(migration_module, "rich_console", console):
        resolved = _resolve_migration_database_url(argparse.Namespace())

    assert resolved is None
    console.print_error.assert_called_once()


@pytest.mark.parametrize(
    ("command_type", "operation_name"),
    [
        (PlanMigrationCommand, "plan_database_migration"),
        (ApplyMigrationCommand, "apply_database_migration"),
    ],
)
def test_migrate_command_handle_short_circuits_when_database_url_is_unresolved(
    command_type: type[BaseCommand], operation_name: str
) -> None:
    """When the URL resolver fails, `handle()` must return False without invoking the migration operation."""
    with (
        patch.object(migration_module, "_resolve_migration_database_url", return_value=None),
        patch(f"filomesa.infrastructure.database.migration_operations.{operation_name}", new=AsyncMock()) as operation,
    ):
        assert command_type().handle(_operator_args(confirm_quiesced=True)) is False

    operation.assert_not_called()


def test_migrate_plan_handle_resolves_database_url_from_file(tmp_path: Path) -> None:
    """End-to-end regression: `migrate plan --database-url-file` must reach the migration operation."""
    database_url_file = tmp_path / "database-url"
    database_url_file.write_text(_DATABASE_URL, encoding="utf-8")
    database_url_file.chmod(0o600)
    db_manager = MagicMock()
    db_manager.close = AsyncMock()

    with (
        patch(
            "filomesa.infrastructure.database.migration_operations.plan_database_migration",
            new=AsyncMock(return_value=_PLAN_RESULT),
        ),
        patch(
            "filomesa.infrastructure.database.connection.DatabaseManager", return_value=db_manager
        ) as manager_factory,
        patch.object(migration_module.rich_console, "print_plain") as print_plain,
    ):
        assert PlanMigrationCommand().handle(argparse.Namespace(database_url_file=database_url_file)) is True

    manager_factory.assert_called_once_with(_DATABASE_URL)
    print_plain.assert_called_once_with(_PLAN_RESULT.model_dump_json())
