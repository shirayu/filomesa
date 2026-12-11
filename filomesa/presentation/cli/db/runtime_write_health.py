"""Runtime write epoch readiness command."""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.constants import EnvVar


class RuntimeWriteHealthCommand(BaseCommand):
    """Check the configured runtime write epoch before protected writes run."""

    name = "runtime-write-health"
    help = "Check runtime write epoch readiness"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle runtime write epoch readiness check."""
        raw_token = os.environ.get(EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value)
        token_file = os.environ.get(f"{EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value}_FILE")
        if raw_token and token_file:
            rich_console.print_error(
                f"{EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value} must use either a value or a file, not both.",
                title="Runtime Write Epoch Not Ready",
            )
            return False
        if token_file:
            try:
                raw_token = read_owner_only_value(Path(token_file), label="Runtime-write epoch token file")
            except AppException as error:
                rich_console.print_error(str(error), title="Runtime Write Epoch Not Ready")
                return False
        if not raw_token:
            rich_console.print_error(
                f"{EnvVar.RUNTIME_WRITE_EPOCH_TOKEN.value} is required for runtime write readiness.",
                title="Runtime Write Epoch Not Ready",
            )
            return False

        from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
            RuntimeWriteEpochReadinessStatus,
            check_runtime_write_epoch_readiness,
        )

        try:
            result = asyncio.run(
                check_runtime_write_epoch_readiness(
                    args.database_url,
                    epoch_token=SecretStr(raw_token),
                )
            )
        except AppException as error:
            rich_console.print_error(str(error), title="Runtime Write Epoch Not Ready")
            return False
        if result.status is RuntimeWriteEpochReadinessStatus.MATCH:
            rich_console.print_success(
                _format_result(result),
                title="Runtime Write Epoch Ready",
            )
            return True

        rich_console.print_error(
            _format_failure(result),
            title="Runtime Write Epoch Not Ready",
        )
        return False


def _format_result(result: Any) -> str:
    from filomesa.infrastructure.database.runtime_write_epoch_readiness import format_runtime_write_epoch_readiness

    return format_runtime_write_epoch_readiness(result)


def _format_failure(result: Any) -> str:
    from filomesa.infrastructure.database.runtime_write_epoch_readiness import format_runtime_write_epoch_failure

    return format_runtime_write_epoch_failure(result)
