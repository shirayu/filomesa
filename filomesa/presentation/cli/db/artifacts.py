"""Operator CLI for repairing current database artifacts."""

from __future__ import annotations

import argparse
import asyncio

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class RepairDatabaseArtifactsCommand(BaseCommand):
    """Repair current grants and database-owned artifacts on a retained database."""

    name = "repair-artifacts"
    help = "Repair current database artifacts after writers are stopped"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        parser.add_argument(
            "--confirm-quiesced",
            action="store_true",
            help="Confirm that application traffic and background writers are stopped",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle current database artifact repair."""
        from filomesa.infrastructure.database.migration_contracts import ArtifactRepairRequest
        from filomesa.infrastructure.database.migration_operations import repair_current_database_artifacts
        from filomesa.presentation.cli.db.migration import print_operation_error, run_with_manager

        try:
            request = ArtifactRepairRequest(confirm_quiesced=args.confirm_quiesced)
            result = asyncio.run(
                run_with_manager(
                    args.database_url,
                    lambda manager: repair_current_database_artifacts(manager, request),
                )
            )
        except (AppException, ValidationError) as error:
            print_operation_error(error, title="Current Database Artifact Repair Failed")
            return False
        rich_console.print_success(
            result.model_dump_json(),
            title="Current Database Artifacts Repaired",
        )
        return True
