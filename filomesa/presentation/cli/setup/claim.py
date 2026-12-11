"""Operator-only setup claim issuance command."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


def _create_operator_uow(db_manager: Any) -> Any:
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return OperatorUnitOfWork(session_factory)


class SetupClaimCommand(BaseCommand):
    """Issue a one-time setup claim as the Docker operator."""

    name = "claim"
    help = "Issue a one-time setup claim (Docker operator only)"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add database URL sources without exposing file contents in argv."""
        parser.add_argument(
            "database_url",
            nargs="?",
            help="Provisioning database URL with operator role membership",
        )
        parser.add_argument(
            "--database-url-file",
            type=Path,
            help="Owner-only file containing the provisioning database URL",
        )

    @staticmethod
    def _resolve_database_url(args: argparse.Namespace) -> str | None:
        """Resolve the claim database URL from exactly one explicit source."""
        raw_database_url = getattr(args, "database_url", None)
        raw_database_url_file = getattr(args, "database_url_file", None)
        database_url = raw_database_url if isinstance(raw_database_url, str) else None
        database_url_file = raw_database_url_file if isinstance(raw_database_url_file, Path) else None
        if database_url is not None and database_url_file is not None:
            rich_console.print_error(
                "Provide the database URL either as an argument or through --database-url-file, not both.",
                title="Configuration Error",
            )
            return None
        if database_url_file is not None:
            try:
                return read_owner_only_value(database_url_file, label="Database URL file")
            except AppException as exc:
                rich_console.print_error(
                    exc.message or "Could not read the database URL file.", title="Configuration Error"
                )
                return None
        if database_url is None:
            rich_console.print_error("A database URL or --database-url-file is required.", title="Configuration Error")
            return None
        return database_url

    def handle(self, args: argparse.Namespace) -> bool:
        database_url = self._resolve_database_url(args)
        if database_url is None:
            return False

        from filomesa.infrastructure.database.connection import DatabaseManager
        from filomesa.usecase.setup.issue_claim import IssueSetupClaimUseCase, IssueSetupClaimUseCaseRequest

        db_manager = DatabaseManager(database_url)

        async def _issue() -> tuple[int, str] | None:
            try:
                use_case = IssueSetupClaimUseCase(_create_operator_uow(db_manager))
                result = await use_case.execute(IssueSetupClaimUseCaseRequest())
                return result.generation, result.token.get_secret_value()
            except AppException as exc:
                rich_console.print_error(exc.message or exc.error_code.value, title="Setup Claim Failed")
                return None
            finally:
                await db_manager.close()

        result = asyncio.run(_issue())
        if result is None:
            return False

        generation, token = result
        rich_console.print_plain(f"{generation}:{token}", markup=False, highlight=False)
        return True


__all__ = ["SetupClaimCommand"]
