"""Secret bundle bootstrap command."""

import argparse
from pathlib import Path

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import SecretBundleScope, ensure_secret_bundle
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class BootstrapSecretsCommand(BaseCommand):
    """Create or validate the deployment secret bundle."""

    name = "secrets"
    help = "Create or validate a deployment secret bundle"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("directory", type=Path, help="Owner-only directory for deployment secret files")
        parser.add_argument("--scope", choices=[scope.value for scope in SecretBundleScope], required=True)

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            bundle = ensure_secret_bundle(args.directory, SecretBundleScope(args.scope))
        except (AppException, OSError) as exc:
            message = exc.message if isinstance(exc, AppException) else "Could not prepare the secret bundle."
            rich_console.print_error(message or "Could not prepare the secret bundle.", title="Bootstrap Failed")
            return False

        rich_console.print_success(
            f"Secret bundle {bundle.version} is ready at {bundle.root}.",
            title="Bootstrap Secrets",
        )
        rich_console.print_plain(f"files={len(bundle.files)}")
        return True


__all__ = ["BootstrapSecretsCommand"]
