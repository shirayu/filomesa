"""Database health check command."""

import argparse
import asyncio

from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class HealthCommand(BaseCommand):
    """Check database health."""

    name = "health"
    help = "Check database health"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        pass

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle database health check."""
        from filomesa.infrastructure.database.connection import DatabaseManager
        from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager

        db_manager = DatabaseManager(args.database_url)

        from filomesa.presentation.app_factory import create_schema_settings

        temp_settings = create_schema_settings(args.database_url)
        database_provisioning_manager = create_database_provisioning_manager(db_manager, temp_settings)

        async def _health() -> bool:
            with rich_console.status("Checking database..."):
                health_ok = await database_provisioning_manager.check_database_health()
                migration_state = await database_provisioning_manager.check_migration_head()
                drift = await database_provisioning_manager.check_schema()

            all_ok = health_ok and migration_state.is_current and not drift.has_drift

            if all_ok:
                rich_console.print_success("Database is ready", title="Database OK")
                return True

            errors: list[str] = []
            if not health_ok:
                errors.append(
                    "Connection or admin user check failed. "
                    "Ensure the database is accessible and at least one active admin user exists."
                )
            if not migration_state.is_current:
                from filomesa.infrastructure.database.migrations import format_migration_head_failure

                errors.append(format_migration_head_failure(migration_state))
            if drift.has_drift:
                drift.log_all()
                errors.append(
                    "Schema mismatch detected. Expected database baseline: "
                    "current SQLModel metadata and current database artifacts. "
                    f"{drift.remediation_message()}"
                )
            rich_console.print_error("\n".join(errors), title="Database Not Ready")
            return False

        return asyncio.run(_health())
