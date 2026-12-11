"""Create or delete a fixed manual UI check user, safe under concurrent invocation.

Multiple agents inside the same dev container may run `create` or `delete`
concurrently. All state transitions happen while holding an exclusive
`flock` on a fixed lockfile, so create/create, delete/delete, and
create/delete races serialize instead of racing on a naive
check-then-mutate sequence.
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import os
import secrets
import socket
import string
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.constants import PasswordValidationSettings
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.config.runtime_write import RuntimeWriteEpochToken
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.infrastructure.database.unit_of_work import (
    RuntimeWriteUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
    SqlAlchemyUnitOfWork,
)
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.infrastructure.storage.s3 import S3StorageService
from filomesa.presentation.constants import EnvVar
from filomesa.usecase.user.create import CreateUserUseCase, CreateUserUseCaseRequest
from filomesa.usecase.user.delete import DeleteUserUseCase, DeleteUserUseCaseRequest

MANUAL_UI_CHECK_USERNAME = "manual-ui-check-user"
MANUAL_UI_CHECK_ROLE = UserRole.USER
DEV_CONTAINER_HOSTNAME = "filomesa-dev"
DEV_DATABASE_HOST = "db"

MANUAL_UI_CHECK_STATE_DIR = Path("/home/appuser/.local/state/filomesa")
LOCK_PATH = MANUAL_UI_CHECK_STATE_DIR / "manual-ui-check-user.lock"
CREDENTIALS_PATH = MANUAL_UI_CHECK_STATE_DIR / "manual-ui-check-user.json"


class ManualUiCheckUserGuardError(RuntimeError):
    """Raised when the dev-container guard rejects running outside the dev container."""


class ManualUiCheckUserCredentials(BaseModel):
    """Credential file schema written for the fixed manual UI check user."""

    model_config = ConfigDict(frozen=True)

    username: str
    password: str


def ensure_state_dir() -> None:
    """Create the persistent state directory and restrict access to its owner."""
    MANUAL_UI_CHECK_STATE_DIR.mkdir(parents=True, exist_ok=True)
    MANUAL_UI_CHECK_STATE_DIR.chmod(0o700)


def check_dev_guard(database_url: str | None) -> None:
    """Reject running outside a single dev-compose container before any DB access.

    The expected DB host defaults to the dev-compose service name (`db`) but can be
    overridden via `FILOMESA_DEV_COMPOSE_DB_HOST` for non-compose setups (e.g. CI)
    that reach the same isolated database under a different hostname.
    """
    if os.environ.get("NODE_ENV") != "development":
        raise ManualUiCheckUserGuardError("NODE_ENV must be 'development' to manage the manual UI check user")
    if socket.gethostname() != DEV_CONTAINER_HOSTNAME:
        raise ManualUiCheckUserGuardError(
            f"hostname must be '{DEV_CONTAINER_HOSTNAME}' to manage the manual UI check user"
        )
    expected_db_host = os.environ.get(EnvVar.DEV_COMPOSE_DB_HOST, DEV_DATABASE_HOST)
    host_matches = database_url is not None and (
        f"@{expected_db_host}:" in database_url or f"@{expected_db_host}/" in database_url
    )
    if not host_matches:
        raise ManualUiCheckUserGuardError(f"{EnvVar.DATABASE_URL} must point at host '{expected_db_host}'")


@contextmanager
def acquire_lock() -> Generator[None]:
    """Hold a blocking exclusive flock for the duration of the state transition."""
    ensure_state_dir()
    LOCK_PATH.touch(exist_ok=True)
    LOCK_PATH.chmod(0o600)
    with LOCK_PATH.open("r+") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def read_credentials() -> ManualUiCheckUserCredentials | None:
    """Read stored credentials for the fixed manual UI check user, if present."""
    if not CREDENTIALS_PATH.exists():
        return None
    return ManualUiCheckUserCredentials.model_validate_json(CREDENTIALS_PATH.read_text())


def write_credentials(credentials: ManualUiCheckUserCredentials) -> None:
    """Atomically write credentials with 0600 permissions."""
    ensure_state_dir()
    tmp_path = CREDENTIALS_PATH.with_suffix(f"{CREDENTIALS_PATH.suffix}.tmp")
    try:
        tmp_path.write_text(credentials.model_dump_json())
        tmp_path.chmod(0o600)
        tmp_path.replace(CREDENTIALS_PATH)
    finally:
        tmp_path.unlink(missing_ok=True)


def delete_credentials() -> None:
    """Delete the stored credentials file if it exists."""
    CREDENTIALS_PATH.unlink(missing_ok=True)


def _generate_strength_guaranteed_password() -> str:
    """Generate a password that always satisfies ensure_password_strength.

    PasswordSecurityService.generate_default_password() only randomly
    includes an uppercase letter or special character among its remaining
    slots, so it can (and does) fail domain password-strength validation.
    This tool owns its own generator instead of depending on that class.
    """
    required = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice(PasswordValidationSettings.SPECIAL_CHARS),
    ]
    alphabet = string.ascii_letters + string.digits + PasswordValidationSettings.SPECIAL_CHARS
    remaining_length = 16 - len(required)
    password_chars = required + [secrets.choice(alphabet) for _ in range(remaining_length)]
    secrets.SystemRandom().shuffle(password_chars)
    return "".join(password_chars)


def _make_uow(db_manager: DatabaseManager) -> SqlAlchemyUnitOfWork:
    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return SqlAlchemyUnitOfWork(session_factory)


def _make_runtime_write_uow(
    db_manager: DatabaseManager,
    epoch_token: RuntimeWriteEpochToken,
) -> RuntimeWriteUnitOfWork:
    """Build the CLI-owned runtime-write transaction for protected deletion."""

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return RuntimeWriteUnitOfWorkIssuer(
        session_factory,
        epoch_token,
        RuntimeWriteOwnerProof(
            issuer_id=RuntimeWriteIssuerId.MANUAL_UI_CHECK_CLI,
            identity="manual-ui-check-user-delete",
        ),
    ).issue()


async def _resolve_active_admin_id(uow: UnitOfWorkInterface) -> UserId | None:
    async with uow:
        admins = await uow.user.get_active_admins_for_update()
        await uow.commit()
        return admins[0].id if admins else None


async def create_manual_ui_check_user(db_manager: DatabaseManager) -> str:
    """Create or reuse the fixed manual UI check user; return the effective password.

    Returns the password that should be persisted to the credential file.
    Raises AppException(FIELD_INVALID) if a same-named user exists that this
    tool does not own (no matching stored credentials), or if stored
    credentials no longer match the persisted user's password.
    """
    password_service_impl = PasswordSecurityService()
    hasher = BoundedPasswordHasher(password_service_impl)
    try:
        password_service = PasswordDomainService(password_service_impl, hasher)
        stored = read_credentials()
        async with _make_uow(db_manager) as uow:
            existing = await uow.user.get_user_by_username(MANUAL_UI_CHECK_USERNAME)
            await uow.commit()

        if existing is None:
            password = stored.password if stored is not None else _generate_strength_guaranteed_password()
            create_usecase = CreateUserUseCase(_make_uow(db_manager), password_service)
            await create_usecase.execute(
                CreateUserUseCaseRequest(
                    username=MANUAL_UI_CHECK_USERNAME,
                    email=None,
                    password=password,
                    role=MANUAL_UI_CHECK_ROLE,
                )
            )
            return password

        if stored is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"User '{MANUAL_UI_CHECK_USERNAME}' already exists but is not owned by this tool",
            )

        auth_uow = _make_uow(db_manager)
        async with auth_uow:
            auth_result = await auth_uow.local_credential.get_user_with_password_hash(MANUAL_UI_CHECK_USERNAME)
            await auth_uow.commit()
        if auth_result is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"User '{MANUAL_UI_CHECK_USERNAME}' disappeared during create",
            )
        _, hashed_password = auth_result
        if not password_service_impl.verify_password(stored.password, hashed_password):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Stored credentials do not match the existing '{MANUAL_UI_CHECK_USERNAME}' user",
            )
        return stored.password
    finally:
        hasher.close()


async def delete_manual_ui_check_user(
    db_manager: DatabaseManager,
    storage: MediaStorageInterface | None = None,
    *,
    runtime_write_epoch_token: RuntimeWriteEpochToken,
) -> None:
    """Delete the fixed manual UI check user and its stored credentials, if owned by this tool."""
    password_service_impl = PasswordSecurityService()
    hasher = BoundedPasswordHasher(password_service_impl)
    try:
        password_service = PasswordDomainService(password_service_impl, hasher)
        stored = read_credentials()

        async with _make_uow(db_manager) as uow:
            existing = await uow.user.get_user_by_username(MANUAL_UI_CHECK_USERNAME)
            await uow.commit()

        if existing is None:
            delete_credentials()
            return

        if stored is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"User '{MANUAL_UI_CHECK_USERNAME}' exists but is not owned by this tool",
            )

        auth_uow = _make_uow(db_manager)
        async with auth_uow:
            auth_result = await auth_uow.local_credential.get_user_with_password_hash(MANUAL_UI_CHECK_USERNAME)
            await auth_uow.commit()
        if auth_result is None:
            delete_credentials()
            return
        domain_user, hashed_password = auth_result
        if not password_service_impl.verify_password(stored.password, hashed_password):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Stored credentials do not match the existing '{MANUAL_UI_CHECK_USERNAME}' user",
            )

        assert domain_user.id is not None

        actor_uow = _make_uow(db_manager)
        actor_id = await _resolve_active_admin_id(actor_uow)
        if actor_id is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                "No active admin available to authorize deleting the manual UI check user",
            )

        delete_usecase = DeleteUserUseCase(
            _make_runtime_write_uow(db_manager, runtime_write_epoch_token),
            password_service,
            storage or _build_storage_service(),
        )
        await delete_usecase.execute(DeleteUserUseCaseRequest(user_id=domain_user.id, actor_user_id=actor_id))
        delete_credentials()
    finally:
        hasher.close()


def _build_storage_service() -> MediaStorageInterface:
    """Build the same S3-compatible storage service production code uses.

    The manual UI check user never owns media, so this is only needed to satisfy
    DeleteUserUseCase's storage-prefix cleanup step.
    """
    environment_storage = EnvironmentSettings().storage  # pyright: ignore[reportCallIssue]  # Values come from environment.
    return S3StorageService(
        StorageSettings(
            bucket=environment_storage.bucket,
            endpoint_url=environment_storage.endpoint_url,
            access_key_id=environment_storage.access_key_id,
            secret_access_key=environment_storage.secret_access_key,
            region=environment_storage.region,
            presigned_url_expires_seconds=environment_storage.presigned_url_expires_seconds,
        )
    )


def _database_url() -> str | None:
    return os.environ.get(EnvVar.DATABASE_URL.value)


async def _run(command: str) -> int:
    database_url = _database_url()
    try:
        check_dev_guard(database_url)
    except ManualUiCheckUserGuardError as exc:
        print(f"dev guard rejected: {exc}", file=sys.stderr)
        return 1

    assert database_url is not None
    db_manager = DatabaseManager(database_url)
    try:
        with acquire_lock():
            if command == "create":
                password = await create_manual_ui_check_user(db_manager)
                write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password))
                print(f"manual UI check user ready; credentials at {CREDENTIALS_PATH}")
            else:
                environment_settings = EnvironmentSettings()  # pyright: ignore[reportCallIssue]  # Values come from environment.
                await delete_manual_ui_check_user(
                    db_manager,
                    runtime_write_epoch_token=environment_settings.runtime_write.epoch_token,
                )
                print(f"manual UI check user '{MANUAL_UI_CHECK_USERNAME}' deleted (or already absent)")
        return 0
    except AppException as exc:
        print(f"{command} failed: {exc.message or exc.error_code.value}", file=sys.stderr)
        return 1
    finally:
        await db_manager.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("create", help="Create or reuse the fixed manual UI check user")
    subparsers.add_parser("delete", help="Delete the fixed manual UI check user")
    args = parser.parse_args(argv)
    return asyncio.run(_run(args.command))


if __name__ == "__main__":
    sys.exit(main())
