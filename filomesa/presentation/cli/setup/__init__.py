"""Setup security boundary commands."""

from filomesa.presentation.cli.base import BaseCommandGroup
from filomesa.presentation.cli.setup.claim import SetupClaimCommand
from filomesa.presentation.cli.setup.complete import SetupCompleteCommand
from filomesa.presentation.cli.setup.server import SetupServerCommand

__all__ = ["SetupClaimCommand", "SetupCommands", "SetupCompleteCommand", "SetupServerCommand"]


class SetupCommands(BaseCommandGroup):
    """Setup security boundary commands."""

    name = "setup"
    help = "Setup security boundary commands"
    commands = {
        "claim": SetupClaimCommand,
        "complete": SetupCompleteCommand,
        "server": SetupServerCommand,
    }
