import argparse
from typing import Any, Protocol


class CommandProtocol(Protocol):
    """Protocol for commands with optional add_arguments method."""

    name: str
    help: str

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle the command execution."""
        ...  # pragma: no cover

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command-specific arguments to parser."""
        ...  # pragma: no cover


class BaseCommand(Protocol):
    """Base class for all CLI commands."""

    name: str = ""
    help: str = ""
    requires_database: bool

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command-specific arguments to parser."""
        ...  # pragma: no cover

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle the command execution."""
        ...  # pragma: no cover


class BaseCommandGroup:
    """Base class for command groups."""

    name: str = ""
    help: str = ""
    commands: dict[str, type[Any]] = {}

    def setup_parser(self, subparsers: Any) -> None:
        """Set up the command group parser."""
        group_parser = subparsers.add_parser(self.name, help=self.help or f"{self.name} management commands")
        command_dest = f"{self.name.replace('-', '_')}_command"

        group_subparsers = group_parser.add_subparsers(
            dest=command_dest, help=f"{self.name} operations", metavar=f"{self.name.upper()}_COMMAND"
        )

        for cmd_class in self.commands.values():
            cmd_instance = cmd_class()
            if isinstance(cmd_instance, BaseCommandGroup):
                cmd_instance.setup_parser(group_subparsers)
                continue

            cmd_parser = group_subparsers.add_parser(cmd_instance.name, help=cmd_instance.help)
            cmd_instance.add_arguments(cmd_parser)
            cmd_parser.set_defaults(func=cmd_instance.handle, requires_database=cmd_instance.requires_database)


class BaseLeafCommand:
    """Base class for top-level leaf commands."""

    name: str = ""
    help: str = ""
    requires_database: bool = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command-specific arguments to parser."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle the command execution."""
        return False

    def setup_parser(self, subparsers: Any) -> None:
        """Register the top-level leaf command."""
        parser = subparsers.add_parser(self.name, help=self.help)
        self.add_arguments(parser)
        parser.set_defaults(func=self.handle, requires_database=self.requires_database)
