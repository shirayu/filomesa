"""Database management commands."""

from filomesa.presentation.cli.base import BaseCommandGroup
from filomesa.presentation.cli.db.artifacts import RepairDatabaseArtifactsCommand
from filomesa.presentation.cli.db.cutover import RuntimeCutoverCommands
from filomesa.presentation.cli.db.health import HealthCommand
from filomesa.presentation.cli.db.migration import DatabaseMigrationCommands
from filomesa.presentation.cli.db.provision import ProvisionCommand
from filomesa.presentation.cli.db.provision_capability_logins import ProvisionCapabilityLoginsCommand
from filomesa.presentation.cli.db.provision_runtime_login import ProvisionRuntimeLoginCommand
from filomesa.presentation.cli.db.runtime_permissions import RuntimePermissionsCommand
from filomesa.presentation.cli.db.runtime_write_health import RuntimeWriteHealthCommand
from filomesa.presentation.cli.db.server_config import DatabaseServerConfigCommands
from filomesa.presentation.cli.db.users import DatabaseUserCommands

__all__ = ["DatabaseCommands"]


class DatabaseCommands(BaseCommandGroup):
    """Database management commands."""

    name = "db"
    help = "Database management commands"
    commands = {
        "provision": ProvisionCommand,
        "provision-capability-logins": ProvisionCapabilityLoginsCommand,
        "provision-runtime-login": ProvisionRuntimeLoginCommand,
        "runtime-permissions": RuntimePermissionsCommand,
        "runtime-write-health": RuntimeWriteHealthCommand,
        "health": HealthCommand,
        "migrate": DatabaseMigrationCommands,
        "server-config": DatabaseServerConfigCommands,
        "users": DatabaseUserCommands,
        "cutover": RuntimeCutoverCommands,
        "repair-artifacts": RepairDatabaseArtifactsCommand,
    }
