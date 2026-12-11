"""Explicit object-storage write/delete health command."""

from __future__ import annotations

import argparse
import asyncio

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import StorageWriteHealthStatus
from filomesa.infrastructure.config.storage_settings import resolve_storage_settings
from filomesa.infrastructure.console import rich_console
from filomesa.infrastructure.storage.s3 import S3StorageService
from filomesa.presentation.cli.base import BaseCommand


class WriteStorageHealthCommand(BaseCommand):
    """Probe storage write and delete permissions using runtime settings."""

    name = "write-health"
    help = "Check object storage write and delete permissions"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        del parser

    def handle(self, args: argparse.Namespace) -> bool:
        """Run the explicit storage probe and render only safe result fields."""
        del args
        try:
            settings = resolve_storage_settings()
        except AppException, ValidationError, ValueError:
            rich_console.print_error(
                "Storage settings are invalid or incomplete.",
                title="Storage Configuration Error",
            )
            return False

        health = asyncio.run(S3StorageService(settings).check_write_health())
        if health.status is StorageWriteHealthStatus.OK:
            rich_console.print_success("Storage write and delete permissions are available.", title="Storage Healthy")
            return True

        details = [f"Status: {health.status.value}"]
        if health.probe_key is not None:
            details.append(f"Probe key: {health.probe_key.to_wire_value()}")
        if health.provider_error_code is not None:
            details.append(f"Provider error code: {health.provider_error_code}")
        if health.cause_type is not None:
            details.append(f"Cause type: {health.cause_type}")
        rich_console.print_error("\n".join(details), title="Storage Write Health Failed")
        return False


__all__ = ["WriteStorageHealthCommand"]
