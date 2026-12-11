"""Runtime database permission readiness command."""

from __future__ import annotations

import argparse
import asyncio

from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class RuntimePermissionsCommand(BaseCommand):
    """Check the runtime login's database permission contract."""

    name = "runtime-permissions"
    help = "Check runtime database permissions"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle runtime database permission readiness check."""
        from filomesa.infrastructure.database.connection import DatabaseManager
        from filomesa.infrastructure.database.runtime_database_permissions import (
            check_runtime_database_permissions_for_manager,
            format_runtime_database_permission_failure,
        )

        db_manager = DatabaseManager(args.database_url)

        async def _check() -> bool:
            try:
                report = await check_runtime_database_permissions_for_manager(db_manager)
            finally:
                await db_manager.close()

            if report.is_ready:
                rich_console.print_success(
                    "Runtime database permissions are ready",
                    title="Runtime Database Permissions OK",
                )
                return True

            rich_console.print_error(
                format_runtime_database_permission_failure(report),
                title="Runtime Database Permissions Not Ready",
            )
            return False

        return asyncio.run(_check())
