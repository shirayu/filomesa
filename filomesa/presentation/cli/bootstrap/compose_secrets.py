"""Compose deployment state bootstrap command."""

import argparse
from pathlib import Path

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.compose_secrets import materialize_compose_secrets
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class BootstrapComposeSecretsCommand(BaseCommand):
    """Prepare deployment state files and database URLs for production Compose."""

    name = "compose-secrets"
    help = "Prepare deployment state files for Compose"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--provisioning-bundle", type=Path, required=True)
        parser.add_argument("--runtime-bundle", type=Path, required=True)
        parser.add_argument("--provisioning-database-root", type=Path, required=True)
        parser.add_argument("--runtime-database-root", type=Path, required=True)

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            materialize_compose_secrets(
                args.provisioning_bundle,
                args.runtime_bundle,
                args.provisioning_database_root,
                args.runtime_database_root,
            )
        except (AppException, OSError) as exc:
            message = exc.message if isinstance(exc, AppException) else str(exc)
            rich_console.print_error(
                message or "Could not prepare Compose deployment state.",
                title="Bootstrap Failed",
            )
            return False

        rich_console.print_success("Compose deployment state is ready.", title="Bootstrap Compose Secrets")
        return True


__all__ = ["BootstrapComposeSecretsCommand"]
