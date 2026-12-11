from filomesa.presentation.cli.base import BaseCommandGroup
from filomesa.presentation.cli.schema_command import SchemaCommand
from filomesa.presentation.cli.server_diagnose import DiagnoseCommand
from filomesa.presentation.cli.start_command import StartCommand

__all__ = ["DiagnoseCommand", "SchemaCommand", "StartCommand", "ServerCommands"]


class ServerCommands(BaseCommandGroup):
    """Server management commands."""

    name = "server"
    help = "Server management commands"
    commands = {
        "start": StartCommand,
        "schema": SchemaCommand,
        "diagnose": DiagnoseCommand,
    }
