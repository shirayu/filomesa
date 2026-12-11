"""Direct database recovery commands for system configuration."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import HttpsOrigin, SystemConfig
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import print_cli_error
from filomesa.presentation.cli.server_config import (
    coerce_server_config_json_value,
    dump_server_config_json,
    set_server_config_nested_value,
)


def _create_uow(db_manager: Any) -> Any:
    """Create a unit of work for the recovery command transaction."""

    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return SqlAlchemyUnitOfWork(session_factory)


def _config_to_update_input(config: SystemConfig) -> Any:
    from filomesa.usecase.system_config import UpdateSystemConfigInput

    """Create the public update shape without exposing stored secrets."""
    payload = config.model_dump(mode="json")
    payload["llm_provider"]["api_key"] = None
    return UpdateSystemConfigInput.model_validate(payload)


def _validation_error(message: str) -> AppException:
    return AppException(ValidationErrorCode.FIELD_INVALID, message=message)


async def _load_config(database_url: str) -> Any:
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.usecase.system_config import GetSystemConfigUseCase, GetSystemConfigUseCaseRequest

    db_manager = DatabaseManager(database_url)
    try:
        response = await GetSystemConfigUseCase(_create_uow(db_manager)).execute(GetSystemConfigUseCaseRequest())
        return _config_to_update_input(response.config)
    finally:
        await db_manager.close()


async def _update_config(database_url: str, payload: Any) -> None:
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.usecase.system_config import UpdateSystemConfigUseCase, UpdateSystemConfigUseCaseRequest

    db_manager = DatabaseManager(database_url)
    try:
        await UpdateSystemConfigUseCase(_create_uow(db_manager)).execute(
            UpdateSystemConfigUseCaseRequest(payload=payload)
        )
    finally:
        await db_manager.close()


class ShowDatabaseServerConfigCommand(BaseCommand):
    """Show system configuration directly from the database."""

    name = "show"
    help = "Show system configuration directly from the database"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        del parser

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            config = asyncio.run(_load_config(args.database_url))
        except AppException as exc:
            print_cli_error(exc, title="Database Server Config Show Failed")
            return False

        rich_console.print_plain(dump_server_config_json(config.model_dump(mode="json", exclude_none=True)))
        return True


class SetDatabaseServerConfigCommand(BaseCommand):
    """Update one system configuration key directly in the database."""

    name = "set"
    help = "Set one system configuration key directly in the database"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("key", type=str, help="Dotted config key")
        parser.add_argument("value", type=str, help="JSON value or plain string")

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.usecase.system_config import UpdateSystemConfigInput

        if args.key.startswith("server.") or args.key == "server":
            print_cli_error(
                _validation_error(
                    "server.host and server.port are now environment-owned. "
                    "Set FILOMESA_API__HOST and FILOMESA_API__PORT instead."
                ),
                title="Database Server Config Update Failed",
            )
            return False
        try:
            current = asyncio.run(_load_config(args.database_url))
            payload = current.model_dump(mode="json", exclude_none=True)
            updated = set_server_config_nested_value(
                payload,
                args.key,
                coerce_server_config_json_value(args.value),
            )
            validated = UpdateSystemConfigInput.model_validate(updated)
            asyncio.run(_update_config(args.database_url, validated))
        except ValidationError:
            print_cli_error(
                _validation_error("Invalid system configuration value."),
                title="Database Server Config Update Failed",
            )
            return False
        except AppException as exc:
            print_cli_error(exc, title="Database Server Config Update Failed")
            return False

        rich_console.print_success("Updated system configuration directly in the database.")
        rich_console.print_table_row(
            args.key,
            json.dumps(coerce_server_config_json_value(args.value), ensure_ascii=False),
        )
        return True


class AddDatabaseServerConfigOriginCommand(BaseCommand):
    """Add one HTTPS origin without replacing existing CORS origins."""

    name = "add-origin"
    help = "Add an HTTPS origin to the server CORS allowlist"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("origin", type=str, help="HTTPS origin, for example https://filomesa.example")

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.usecase.system_config import UpdateSystemConfigInput

        try:
            origin = HttpsOrigin(value=args.origin).value
            current = asyncio.run(_load_config(args.database_url))
            if origin in current.cors.origins:
                rich_console.print_success("Origin is already present in server CORS configuration.")
                return True

            payload = current.model_dump(mode="json", exclude_none=True)
            payload["cors"]["origins"].append(origin)
            validated = UpdateSystemConfigInput.model_validate(payload)
            asyncio.run(_update_config(args.database_url, validated))
        except ValidationError:
            print_cli_error(
                _validation_error("Invalid HTTPS origin or system configuration."),
                title="Database Server Config Add Origin Failed",
            )
            return False
        except AppException as exc:
            print_cli_error(exc, title="Database Server Config Add Origin Failed")
            return False

        rich_console.print_success("Added HTTPS origin to server CORS configuration.")
        rich_console.print_table_row("cors.origins", json.dumps(validated.cors.origins, ensure_ascii=False))
        return True


class ImportDatabaseServerConfigCommand(BaseCommand):
    """Import system configuration directly into the database."""

    name = "import"
    help = "Import system configuration JSON directly into the database"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("input", type=str, help="Input JSON file path")

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.usecase.system_config import UpdateSystemConfigInput

        try:
            raw_payload: Any = json.loads(Path(args.input).read_text(encoding="utf-8"))
            payload = UpdateSystemConfigInput.model_validate(raw_payload)
            asyncio.run(_update_config(args.database_url, payload))
        except OSError, json.JSONDecodeError:
            print_cli_error(
                _validation_error("Unable to read a valid system configuration JSON file."),
                title="Database Server Config Import Failed",
            )
            return False
        except ValidationError:
            print_cli_error(
                _validation_error("Invalid system configuration payload."),
                title="Database Server Config Import Failed",
            )
            return False
        except AppException as exc:
            print_cli_error(exc, title="Database Server Config Import Failed")
            return False

        rich_console.print_success("Imported system configuration directly into the database.")
        return True


class DatabaseServerConfigCommands(BaseCommandGroup):
    """Direct database system configuration recovery commands."""

    name = "server-config"
    help = "Direct database system configuration recovery commands"
    commands = {
        "show": ShowDatabaseServerConfigCommand,
        "set": SetDatabaseServerConfigCommand,
        "import": ImportDatabaseServerConfigCommand,
        "add-origin": AddDatabaseServerConfigOriginCommand,
    }
