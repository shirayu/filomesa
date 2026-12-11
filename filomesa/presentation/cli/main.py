import argparse
import sys

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.auth import AuthCommands
from filomesa.presentation.cli.base import BaseCommandGroup, BaseLeafCommand
from filomesa.presentation.cli.bootstrap import BootstrapCommands
from filomesa.presentation.cli.chat import AskCommand, ReplCommand, SessionCommands
from filomesa.presentation.cli.config import ConfigCommands
from filomesa.presentation.cli.db import DatabaseCommands
from filomesa.presentation.cli.models import ModelCommands
from filomesa.presentation.cli.server import ServerCommands
from filomesa.presentation.cli.server_config import ServerConfigCommands
from filomesa.presentation.cli.setup import SetupCommands
from filomesa.presentation.cli.storage import StorageCommands
from filomesa.presentation.constants import EnvVar


class CLI:
    """Main CLI class."""

    def __init__(self):
        """Initialize CLI with command groups."""
        self.command_groups: list[BaseCommandGroup | BaseLeafCommand] = [
            DatabaseCommands(),
            BootstrapCommands(),
            ServerCommands(),
            AuthCommands(),
            ConfigCommands(),
            ServerConfigCommands(),
            ModelCommands(),
            SessionCommands(),
            SetupCommands(),
            StorageCommands(),
            AskCommand(),
            ReplCommand(),
        ]

    def create_parser(self) -> argparse.ArgumentParser:
        """Create the main argument parser."""
        from filomesa.presentation.config_factory import create_app_info

        app_info = create_app_info()
        parser = argparse.ArgumentParser(description="filomesa CLI", prog="filomesa")
        parser.add_argument("--version", action="version", version=f"%(prog)s {app_info.version}")

        if not self.command_groups:
            return parser

        subparsers = parser.add_subparsers(dest="command", help="Available commands", metavar="COMMAND")

        # Set up all command groups
        for command_group in self.command_groups:
            command_group.setup_parser(subparsers)

        return parser

    def run(self, argv: list[str] | None = None) -> bool:
        """Run the CLI."""
        parser = self.create_parser()
        args = parser.parse_args(argv)

        if args.command is None:
            parser.print_help()
            return True

        # Check if command requires database
        requires_database = getattr(args, "requires_database", True)

        if requires_database:
            try:
                bootstrap = DatabaseBootstrapSettings()  # pyright: ignore[reportCallIssue]  # Value comes from environment.
            except ValidationError:
                rich_console.print_error(
                    f"Environment variable {EnvVar.DATABASE_URL} is required but not set, "
                    "and no valid operator config file was found.",
                    title="Configuration Error",
                )
                return False
            except AppException as exc:
                rich_console.print_error(exc.message or "Invalid operator config file.", title="Configuration Error")
                return False
            args.database_url = bootstrap.database_url

        # Execute the appropriate command
        if hasattr(args, "func"):
            return args.func(args)
        else:
            parser.print_help()
            return False


def main(argv: list[str] | None = None) -> int:
    """Main CLI entry point."""
    cli = CLI()
    return 0 if cli.run(argv) else 1


if __name__ == "__main__":  # pragma: no cover - Direct script execution, tested via main() unit tests
    sys.exit(main())
