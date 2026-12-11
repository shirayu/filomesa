"""Runtime write epoch recovery bootstrap command."""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import SecretBundleFile
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand

# Keyed by RuntimeEpochRecoveryOutcome values; the recovery module is imported lazily so `--help` stays light.
_OUTCOME_MESSAGES = {
    "no-retained-epoch": "No retained runtime write epoch; nothing to recover.",
    "already-matched": "Runtime write epoch token already matches the database.",
    "adopted-legacy-token": ("Runtime write epoch token was restored from the legacy deployment state."),
}


class BootstrapRuntimeEpochCommand(BaseCommand):
    """Restore the runtime write epoch token of a retained database from legacy state."""

    name = "runtime-epoch"
    help = "Restore the runtime write epoch token for a retained database from legacy deployment state"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--provisioning-database-url-file", type=Path, required=True)
        parser.add_argument("--runtime-bundle", type=Path, required=True)
        parser.add_argument("--legacy-bundle", type=Path, default=None)

    def handle(self, args: argparse.Namespace) -> bool:
        from filomesa.infrastructure.bootstrap import runtime_epoch_recovery

        try:
            database_url = read_owner_only_value(
                args.provisioning_database_url_file, label="Provisioning database URL file"
            )
            active_epoch = asyncio.run(runtime_epoch_recovery.read_retained_active_epoch(database_url))
            result = runtime_epoch_recovery.recover_runtime_epoch_token(
                active_epoch=active_epoch,
                runtime_token_file=args.runtime_bundle / SecretBundleFile.RUNTIME_WRITE_EPOCH.value,
                legacy_bundle_root=args.legacy_bundle,
            )
        except (AppException, OSError, SQLAlchemyError) as exc:
            message = exc.message if isinstance(exc, AppException) else "Could not read deployment or database state."
            rich_console.print_error(
                message or "Could not recover the runtime write epoch token.",
                title="Runtime Epoch Recovery Failed",
            )
            return False

        rich_console.print_success(_OUTCOME_MESSAGES[result.outcome.value], title="Runtime Epoch Recovery")
        return True


__all__ = ["BootstrapRuntimeEpochCommand"]
