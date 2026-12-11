"""Operator-only user credential recovery commands."""

from __future__ import annotations

import argparse
import asyncio
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path
from typing import Any

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.config.bounded_offload import PasswordHasherSettings
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import print_cli_error


def _create_operator_uow(db_manager: Any) -> Any:
    from sqlalchemy.ext.asyncio import AsyncSession

    from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return OperatorUnitOfWork(session_factory)


class ResetUserPasswordCommand(BaseCommand):
    """Reset one local password using an operator database connection."""

    name = "reset-password"
    help = "Reset one user's password (operator database only)"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("username", help="Username to reset")
        parser.add_argument(
            "--operator-database-url-file",
            type=Path,
            default=Path("/run/filomesa-provisioning/database/operator/database-url"),
            help="Owner-only file containing the operator database URL",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            database_url = read_owner_only_value(
                args.operator_database_url_file,
                label="Operator database URL file",
            )
        except AppException as exc:
            print_cli_error(exc, title="Password Reset Failed")
            return False

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                password = getpass("New password: ")
                confirmation = getpass("Confirm new password: ")
        except GetPassWarning:
            rich_console.print_error(
                "Hidden password input is unavailable. Use a terminal that supports echo-free input.",
                title="Password Reset Failed",
            )
            return False
        except EOFError, KeyboardInterrupt:
            rich_console.print_error("Password reset cancelled.", title="Password Reset Failed")
            return False

        if password != confirmation:
            rich_console.print_error("Passwords do not match.", title="Password Reset Failed")
            return False

        from filomesa.infrastructure.database.connection import DatabaseManager
        from filomesa.usecase.auth import ResetPasswordUseCase, ResetPasswordUseCaseRequest

        db_manager = DatabaseManager(database_url)
        settings = PasswordHasherSettings()
        hasher = BoundedPasswordHasher(
            PasswordSecurityService(),
            max_workers=settings.max_workers,
            queue_limit=settings.queue_limit,
            acquire_timeout=settings.acquire_timeout,
            call_timeout=settings.call_timeout,
        )
        password_service = PasswordDomainService(PasswordSecurityService(), hasher)

        async def _reset() -> bool:
            try:
                result = await ResetPasswordUseCase(_create_operator_uow(db_manager), password_service).execute(
                    ResetPasswordUseCaseRequest(username=args.username, new_password=password)
                )
            except AppException as exc:
                print_cli_error(exc, title="Password Reset Failed")
                return False
            finally:
                hasher.close()
                await db_manager.close()

            rich_console.print_success(f"Password reset completed for {result.username}.")
            return True

        return asyncio.run(_reset())


class DatabaseUserCommands(BaseCommandGroup):
    """Database user recovery commands."""

    name = "users"
    help = "Database user recovery commands"
    commands = {"reset-password": ResetUserPasswordCommand}


__all__ = ["DatabaseUserCommands", "ResetUserPasswordCommand"]
