"""Headless setup completion command sharing the API's request/use case contract."""

from __future__ import annotations

import argparse
import asyncio
import os
from typing import Any

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand

_SAFE_INPUT_ERROR = "Request input on the given file descriptor was not valid JSON matching the setup contract."


class SetupCompleteCommand(BaseCommand):
    """Complete setup headlessly by reading a request from a file descriptor.

    Never accepts the claim token or admin password as an option, environment
    variable, or file path: the only input channel is `--input-fd`, which the
    caller must point at a pipe, not argv, so the values never appear in
    process listings, shell history, or persisted logs.
    """

    name = "complete"
    help = "Complete setup headlessly from a request read off a file descriptor"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "database_url",
            help="Runtime-only database URL (same credential the setup server uses)",
        )
        parser.add_argument(
            "--input-fd",
            type=int,
            required=True,
            help="File descriptor to read the CompleteSetupRequest JSON payload from",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        request = self._read_request(args.input_fd)
        if request is None:
            return False

        from sqlalchemy.ext.asyncio import AsyncSession

        from filomesa.domain.services.password_service import PasswordDomainService
        from filomesa.infrastructure.database.connection import DatabaseManager
        from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
        from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
        from filomesa.infrastructure.security.services import PasswordSecurityService
        from filomesa.usecase.setup.complete_setup import CompleteSetupUseCase, CompleteSetupUseCaseRequest

        db_manager = DatabaseManager(args.database_url)
        hasher = BoundedPasswordHasher(PasswordSecurityService())

        async def _complete() -> str | None:
            try:

                def session_factory() -> AsyncSession:
                    return AsyncSession(db_manager.engine)

                uow = SqlAlchemyUnitOfWork(session_factory)
                password_service = PasswordDomainService(PasswordSecurityService(), hasher)
                use_case = CompleteSetupUseCase(uow, password_service)
                result = await use_case.execute(
                    CompleteSetupUseCaseRequest(
                        claim_generation=request.claim_generation,
                        claim_token=request.claim_token,
                        admin_username=request.admin_username,
                        admin_email=request.admin_email,
                        admin_password=request.admin_password,
                    )
                )
                return result.admin_username
            except AppException as exc:
                rich_console.print_error(exc.message or exc.error_code.value, title="Setup Completion Failed")
                return None
            finally:
                hasher.close()
                await db_manager.close()

        admin_username = asyncio.run(_complete())
        if admin_username is None:
            return False

        rich_console.print_success(f"Setup complete. Initial admin '{admin_username}' created.", title="Setup")
        return True

    def _read_request(self, input_fd: int) -> Any | None:
        from filomesa.presentation.schemas.requests.setup import CompleteSetupRequest

        try:
            with os.fdopen(input_fd, "r", encoding="utf-8", closefd=True) as stream:
                raw = stream.read()
        except OSError as exc:
            rich_console.print_error(f"Could not read from file descriptor {input_fd}: {exc}", title="Input Error")
            return None

        try:
            return CompleteSetupRequest.model_validate_json(raw)
        except ValidationError:
            rich_console.print_error(_SAFE_INPUT_ERROR, title="Input Error")
            return None


__all__ = ["SetupCompleteCommand"]
