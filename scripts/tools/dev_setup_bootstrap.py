"""Dev/test setup bootstrap: claim + complete in one call.

Local development and test fixtures need a ready-to-use database with an
admin. When no password option is provided, the password is requested without
echoing it. This script drives the same use cases the CLI and API call, so it
stays a thin composition of the checked-in contract rather than a second
implementation of claim issuance or completion.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork, SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.setup.complete_setup import CompleteSetupUseCase, CompleteSetupUseCaseRequest
from filomesa.usecase.setup.issue_claim import IssueSetupClaimUseCase, IssueSetupClaimUseCaseRequest

_DEFAULT_ADMIN_USERNAME = "admin"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_url", nargs="?", help="Operator database URL")
    parser.add_argument(
        "--database-url-file",
        type=Path,
        help="Owner-only file containing the operator database URL",
    )
    parser.add_argument(
        "--runtime-database-url-file",
        type=Path,
        required=True,
        help="Owner-only file containing the runtime database URL",
    )
    parser.add_argument("--admin-username", default=_DEFAULT_ADMIN_USERNAME)
    parser.add_argument("--admin-email", default=None)
    parser.add_argument("--admin-password")
    return parser.parse_args()


def _resolve_database_urls(args: argparse.Namespace) -> tuple[str, str]:
    database_url_file = getattr(args, "database_url_file", None)
    if args.database_url is not None and database_url_file is not None:
        raise ValueError("Provide the operator database URL either as an argument or through --database-url-file")
    if database_url_file is not None:
        operator_database_url = read_owner_only_value(database_url_file, label="Operator database URL file")
    elif args.database_url is not None:
        operator_database_url = args.database_url
    else:
        raise ValueError("An operator database URL or --database-url-file is required")
    runtime_database_url = read_owner_only_value(
        args.runtime_database_url_file,
        label="Runtime database URL file",
    )
    return operator_database_url, runtime_database_url


async def _bootstrap(args: argparse.Namespace) -> None:
    operator_database_url, runtime_database_url = _resolve_database_urls(args)
    operator_db_manager = DatabaseManager(operator_database_url)
    runtime_db_manager = DatabaseManager(runtime_database_url)
    hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:

        def operator_session_factory() -> AsyncSession:
            return AsyncSession(operator_db_manager.engine)

        try:
            claim_result = await IssueSetupClaimUseCase(OperatorUnitOfWork(operator_session_factory)).execute(
                IssueSetupClaimUseCaseRequest()
            )
        except AppException as exc:
            if exc.error_code is SetupErrorCode.INSTALLATION_ALREADY_COMPLETE:
                print("Database setup is already complete; skipping administrator setup.")
                return
            raise

        if args.admin_password is None:
            args.admin_password = getpass.getpass("Admin password: ")

        password_service = PasswordDomainService(PasswordSecurityService(), hasher)

        def runtime_session_factory() -> AsyncSession:
            return AsyncSession(runtime_db_manager.engine)

        await CompleteSetupUseCase(SqlAlchemyUnitOfWork(runtime_session_factory), password_service).execute(
            CompleteSetupUseCaseRequest(
                claim_generation=claim_result.generation,
                claim_token=claim_result.token,
                admin_username=args.admin_username,
                admin_email=args.admin_email,
                admin_password=SecretStr(args.admin_password),
            )
        )
    finally:
        hasher.close()
        await operator_db_manager.close()
        await runtime_db_manager.close()


def main() -> None:
    asyncio.run(_bootstrap(_parse_args()))


if __name__ == "__main__":
    main()
