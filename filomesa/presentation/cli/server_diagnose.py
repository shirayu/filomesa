"""CLI command for read-only backend startup diagnosis."""

from __future__ import annotations

import argparse
import asyncio

from filomesa.infrastructure.console import rich_console
from filomesa.infrastructure.server.startup_report import StartupDisposition
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.cli.startup_report_renderer import render_startup_report


class DiagnoseCommand(BaseCommand):
    """Check backend startup prerequisites without applying changes."""

    name = "diagnose"
    help = "Check backend startup prerequisites without mutation"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add command arguments."""
        del parser

    def handle(self, args: argparse.Namespace) -> bool:
        """Run all read-only probes and return failure only for fatal reports."""

        async def _diagnose() -> bool:
            from filomesa.infrastructure.server.startup_diagnostics import (
                ReadOnlyStartupProbes,
                collect_startup_diagnostics,
            )
            from filomesa.presentation.app_factory import load_runtime_settings
            from filomesa.presentation.recovery_sweep import check_startup_recovery_wiring

            probes = ReadOnlyStartupProbes(args.database_url, load_runtime_settings, check_startup_recovery_wiring)
            try:
                reports = await collect_startup_diagnostics(probes)
            finally:
                await probes.close()

            rich_console.print_header("Backend Diagnosis", "Read-only startup prerequisite checks")
            for report in reports:
                title = "Backend Not Ready" if report.disposition is StartupDisposition.FATAL else "Backend Degraded"
                rich_console.print_error(render_startup_report(report), title=title)
            rich_console.print_info(
                "Database role: this diagnosis uses FILOMESA_DATABASE_URL and the runtime login. "
                "`filomesa db health` and `task db:check` use the provisioning URL and remain DB-only checks."
            )
            rich_console.print_info(
                "Startup-only mutation not run: recovery sweep, scheduler start, migration apply, "
                "artifact repair, cutover, bucket creation, and provider default creation were not executed. "
                "This command does not claim complete serving readiness."
            )
            return not any(report.disposition is StartupDisposition.FATAL for report in reports)

        try:
            return asyncio.run(_diagnose())
        except Exception as error:
            del error
            rich_console.print_error(
                "Backend diagnosis could not complete. Inspect the diagnostic logs and verify the runtime database.",
                title="Backend Diagnosis Error",
            )
            return False


__all__ = ["DiagnoseCommand"]
