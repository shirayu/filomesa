"""Database runtime login provisioning command."""

import argparse
import asyncio
from pathlib import Path

from filomesa.infrastructure.bootstrap.secret_bundle import read_runtime_database_credential
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class ProvisionRuntimeLoginCommand(BaseCommand):
    """Provision a login bound only to the runtime database capability role."""

    name = "provision-runtime-login"
    help = "Provision a runtime-only database login"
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

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle runtime login provisioning."""

        async def _provision() -> str:
            from filomesa.infrastructure.database.capability_role_provisioning import provision_runtime_login

            provisioning_url = read_owner_only_value(
                args.provisioning_url_file,
                label="Provisioning database URL file",
            )
            credential = read_runtime_database_credential(args.secret_bundle)
            result = await provision_runtime_login(
                provisioning_url,
                credential=credential,
            )
            return result.login

        login = asyncio.run(_provision())
        rich_console.print_success(f"Runtime database login provisioned: {login}", title="Database Runtime Login")
        return True
