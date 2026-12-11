"""Operator CLI for retained-database migration."""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import print_cli_error


async def _run_with_manager[ResultT](
    database_url: str,
    operation: Callable[[Any], Awaitable[ResultT]],
) -> ResultT:
    from filomesa.infrastructure.database.connection import DatabaseManager

    db_manager = DatabaseManager(database_url)
    try:
        return await operation(db_manager)
    finally:
        await db_manager.close()


def _print_operation_error(error: AppException | ValidationError, *, title: str) -> None:
    if isinstance(error, AppException):
        print_cli_error(error, title=title)
    else:
        rich_console.print_error(str(error), title=title)


async def run_with_manager[ResultT](
    database_url: str,
    operation: Callable[[Any], Awaitable[ResultT]],
) -> ResultT:
    """Run a database operation with a managed connection lifecycle."""
    return await _run_with_manager(database_url, operation)


def print_operation_error(error: AppException | ValidationError, *, title: str) -> None:
    """Render a database operation error for a CLI command."""
    _print_operation_error(error, title=title)


def _add_database_url_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the optional explicit database URL sources shared by migrate subcommands."""
    parser.add_argument(
        "database_url",
        nargs="?",
        help="Database URL; if omitted, falls back to FILOMESA_DATABASE_URL and operator config resolution",
    )
    parser.add_argument(
        "--database-url-file",
        type=Path,
        help="Owner-only file containing the database URL",
    )


def _resolve_migration_database_url(args: argparse.Namespace) -> str | None:
    """Resolve the migration database URL from an explicit source, else bootstrap settings.

    Mirrors ``db provision``'s explicit-source exclusivity and owner-only file
    validation, but falls back to the existing environment/operator-config
    resolution used by `CLI.run()` when no explicit URL is given, preserving
    the current `task db:upgrade` wrapper contract.
    """
    raw_database_url: object = getattr(args, "database_url", None)
    database_url = raw_database_url if isinstance(raw_database_url, str) else None
    raw_database_url_file: object = getattr(args, "database_url_file", None)
    database_url_file = raw_database_url_file if isinstance(raw_database_url_file, Path) else None
    if database_url is not None and database_url_file is not None:
        rich_console.print_error(
            "Provide the database URL either as an argument or through --database-url-file, not both.",
            title="Configuration Error",
        )
        return None
    if database_url_file is not None:
        try:
            return read_owner_only_value(database_url_file, label="Database URL file")
        except AppException as exc:
            rich_console.print_error(
                exc.message or "Could not read the database URL file.", title="Configuration Error"
            )
            return None
    if database_url is not None:
        return database_url
    try:
        bootstrap = DatabaseBootstrapSettings()  # pyright: ignore[reportCallIssue]  # Value comes from environment.
    except ValidationError:
        rich_console.print_error(
            "A database URL, --database-url-file, FILOMESA_DATABASE_URL, or a valid operator config file is required.",
            title="Configuration Error",
        )
        return None
    except AppException as exc:
        rich_console.print_error(exc.message or "Invalid operator config file.", title="Configuration Error")
        return None
    return bootstrap.database_url


class PlanMigrationCommand(BaseCommand):
    name = "plan"
    help = "Show the read-only database upgrade plan"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        _add_database_url_arguments(parser)

    def handle(self, args: argparse.Namespace) -> bool:
        database_url = _resolve_migration_database_url(args)
        if database_url is None:
            return False
        from filomesa.infrastructure.database.migration_operations import plan_database_migration

        try:
            result = asyncio.run(_run_with_manager(database_url, plan_database_migration))
        except (AppException, ValidationError) as error:
            _print_operation_error(error, title="Database Migration Plan Failed")
            return False
        rich_console.print_plain(result.model_dump_json())
        return True


class ApplyMigrationCommand(BaseCommand):
    name = "apply"
    help = "Upgrade a quiesced database atomically; this is not Alembic offline SQL mode"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        _add_database_url_arguments(parser)
        parser.add_argument(
            "--confirm-quiesced",
            action="store_true",
            help="Confirm that application traffic and background writers are stopped",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        database_url = _resolve_migration_database_url(args)
        if database_url is None:
            return False
        from filomesa.infrastructure.database.migration_operations import (
            MigrationApplyRequest,
            apply_database_migration,
        )

        try:
            request = MigrationApplyRequest(confirm_quiesced=args.confirm_quiesced)
            result = asyncio.run(
                _run_with_manager(
                    database_url,
                    lambda manager: apply_database_migration(manager, request),
                )
            )
        except (AppException, ValidationError) as error:
            _print_operation_error(error, title="Database Migration Apply Failed")
            return False
        rich_console.print_plain(result.model_dump_json())
        return True


class DatabaseMigrationCommands(BaseCommandGroup):
    name = "migrate"
    help = "Plan or apply a transaction-safe migration while application writers are stopped"
    commands = {
        "plan": PlanMigrationCommand,
        "apply": ApplyMigrationCommand,
    }
