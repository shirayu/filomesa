"""Object storage management commands."""

from filomesa.presentation.cli.base import BaseCommandGroup
from filomesa.presentation.cli.storage.provision import ProvisionStorageCommand
from filomesa.presentation.cli.storage.write_health import WriteStorageHealthCommand

__all__ = ["StorageCommands"]


class StorageCommands(BaseCommandGroup):
    """Object storage management commands."""

    name = "storage"
    help = "Object storage management commands"
    commands = {
        "provision": ProvisionStorageCommand,
        "write-health": WriteStorageHealthCommand,
    }
