"""Deployment bootstrap commands."""

from filomesa.presentation.cli.base import BaseCommandGroup
from filomesa.presentation.cli.bootstrap.compose_secrets import BootstrapComposeSecretsCommand
from filomesa.presentation.cli.bootstrap.runtime_epoch import BootstrapRuntimeEpochCommand
from filomesa.presentation.cli.bootstrap.secrets import BootstrapSecretsCommand

__all__ = ["BootstrapCommands"]


class BootstrapCommands(BaseCommandGroup):
    """Commands that prepare deployment-owned local artifacts."""

    name = "bootstrap"
    help = "Deployment bootstrap commands"
    commands = {
        "secrets": BootstrapSecretsCommand,
        "compose-secrets": BootstrapComposeSecretsCommand,
        "runtime-epoch": BootstrapRuntimeEpochCommand,
    }
