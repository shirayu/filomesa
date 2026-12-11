"""Database capability login provisioning command."""

import argparse
import asyncio
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import (
    DEFAULT_OPERATOR_DATABASE_LOGIN,
    RuntimeDatabaseCredential,
    read_runtime_database_credential,
)
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


def _read_operator_database_credential(path: Path) -> RuntimeDatabaseCredential:
    """Read the generated operator URL without exposing its password."""
    operator_url = read_owner_only_value(path, label="Operator database URL file")
    try:
        parsed = make_url(operator_url)
    except (ArgumentError, TypeError, ValueError) as exc:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message="Operator database URL file contains an invalid database URL",
        ) from exc
    if parsed.username != DEFAULT_OPERATOR_DATABASE_LOGIN or not parsed.password:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            message="Operator database URL file does not match the deployment contract",
        )
    return RuntimeDatabaseCredential(login=parsed.username, password=SecretStr(parsed.password))


class ProvisionCapabilityLoginsCommand(BaseCommand):
    """Provision the separate runtime and operator database logins."""

    name = "provision-capability-logins"
    help = "Provision runtime-only and operator-only database logins"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        parser.add_argument(
            "--provisioning-url-file",
            required=True,
            type=Path,
            help="Owner-only file containing the provisioning database URL",
        )
        parser.add_argument(
            "--secret-bundle",
            required=True,
            type=Path,
            help="Owner-only deployment secret bundle directory",
        )
        parser.add_argument(
            "--operator-url-file",
            required=True,
            type=Path,
            help="Owner-only file containing the operator database URL",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        """Provision both capability-bound logins without printing credentials."""
        try:
            provisioning_url = read_owner_only_value(
                args.provisioning_url_file,
                label="Provisioning database URL file",
            )
            runtime_credential = read_runtime_database_credential(args.secret_bundle)
            operator_credential = _read_operator_database_credential(args.operator_url_file)
        except AppException as exc:
            rich_console.print_error(exc.message or "Invalid database provisioning input.", title="Configuration Error")
            return False

        async def _provision() -> None:
            from filomesa.infrastructure.database.capability_role_provisioning import (
                provision_operator_login,
                provision_runtime_login,
            )

            await provision_runtime_login(provisioning_url, credential=runtime_credential)
            await provision_operator_login(provisioning_url, credential=operator_credential)

        asyncio.run(_provision())
        rich_console.print_success(
            "Runtime and operator database logins provisioned.",
            title="Database Capability Logins",
        )
        return True


__all__ = ["ProvisionCapabilityLoginsCommand"]
