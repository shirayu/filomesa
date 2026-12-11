"""Object storage provisioning command."""

from __future__ import annotations

import argparse

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class ProvisionStorageCommand(BaseCommand):
    """Create the media bucket and apply its lifecycle policy."""

    name = "provision"
    help = "Create the media bucket and apply its lifecycle policy"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        pass

    def handle(self, args: argparse.Namespace) -> bool:
        """Provision storage from the environment-owned storage settings."""
        from filomesa.infrastructure.storage.provisioning import (
            StorageProvisioningRetrySettings,
            StorageProvisioningSettings,
            create_s3_client,
            provision_storage,
        )

        try:
            settings = StorageProvisioningSettings()  # pyright: ignore[reportCallIssue]  # Values come from environment.
            retry = StorageProvisioningRetrySettings()
        except ValidationError:
            rich_console.print_error(
                "Storage provisioning settings are invalid or incomplete.",
                title="Storage Configuration Error",
            )
            return False

        try:
            client = create_s3_client(settings)
            with rich_console.status(f"Provisioning storage bucket {settings.bucket}..."):
                provision_storage(
                    client,
                    bucket=settings.bucket,
                    max_attempts=retry.max_attempts,
                    retry_interval_seconds=retry.retry_interval_seconds,
                )
        except AppException as error:
            rich_console.print_error(error.message or error.error_code.value, title="Storage Provisioning Failed")
            return False

        rich_console.print_success(
            f"Storage bucket {settings.bucket} is ready with the pending-media lifecycle policy.",
            title="Storage Provisioned",
        )
        return True


__all__ = ["ProvisionStorageCommand"]
