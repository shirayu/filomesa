"""Initialize test database with fixtures for E2E tests."""

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Any

import asyncpg
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.services.password_service import PasswordDomainService, PasswordServiceInterface
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.user.create import CreateUserUseCase, CreateUserUseCaseRequest
from tests.database_bootstrap_urls import require_provisioning_database_url
from tests.database_role_provisioning import (
    create_database_login,
    drop_database_login,
    provision_test_capability_roles,
)
from tests.settings_factory import make_test_settings


def _asyncpg_url(sqlalchemy_url: str) -> str:
    url = make_url(sqlalchemy_url)
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def _admin_url(sqlalchemy_url: str) -> str:
    return make_url(sqlalchemy_url).set(database="postgres").render_as_string(hide_password=False)


async def create_postgres_database(base_url: str, database_name: str) -> None:
    """Create a PostgreSQL database, dropping it first if it already exists."""
    conn = await asyncpg.connect(_asyncpg_url(_admin_url(base_url)))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
        await conn.execute(f"CREATE DATABASE {quoted}")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def drop_postgres_database(base_url: str, database_name: str) -> None:
    """Drop a PostgreSQL database if it exists."""
    conn = await asyncpg.connect(_asyncpg_url(_admin_url(base_url)))  # pyright: ignore[reportUnknownVariableType,reportUnknownMemberType]  # asyncpg lacks top-level stubs
    try:
        quoted = '"' + database_name.replace('"', '""') + '"'
        await conn.execute(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)")  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs
    finally:
        await conn.close()  # pyright: ignore[reportUnknownMemberType]  # asyncpg lacks top-level stubs


async def provision_runtime_login(base_url: str, login: str) -> str:
    """Provision a disjoint, non-superuser login bound to `filomesa_runtime` and print its URL.

    The real server binds every transaction to the `filomesa_runtime` capability role
    (`bind_database_role`), which fails closed for superuser/prohibited-attribute logins.
    E2E tests must start the server with a dedicated login, the same way
    `tests/integration/conftest.py` does for integration tests.
    """
    admin_url = _admin_url(base_url)
    await provision_test_capability_roles(admin_url)
    password = uuid.uuid4().hex
    await create_database_login(admin_url, login=login, password=password, capability_role="filomesa_runtime")
    return make_url(base_url).set(username=login, password=password).render_as_string(hide_password=False)


async def drop_runtime_login(base_url: str, login: str) -> None:
    """Drop a previously provisioned runtime login."""
    await drop_database_login(_admin_url(base_url), login=login)


async def setup_e2e_run(
    base_url: str,
    fixtures_path: Path,
    *,
    database_name: str,
    runtime_login: str,
    epoch_token: str,
) -> str:
    """Provision a full E2E run: database, schema/fixtures, runtime login.

    Runs the three E2E setup steps in one process instead of three, in the same
    order the shell runner previously invoked them as separate `init_test_db.py`
    subprocesses. A failure in any step raises immediately with a diagnostic,
    matching the previous fail-fast behavior of each standalone subprocess.

    Returns the provisioned runtime login's connection URL, which the caller
    uses to start the application server.
    """
    await create_postgres_database(base_url, database_name)
    migration_url = make_url(base_url).set(database=database_name).render_as_string(hide_password=False)
    initialized = await initialize_database(migration_url, fixtures_path, epoch_token)
    if not initialized:
        raise RuntimeError(f"E2E setup: failed to initialize database schema/fixtures for {database_name!r}")
    return await provision_runtime_login(migration_url, runtime_login)


async def cleanup_e2e_run(
    base_url: str,
    *,
    database_name: str,
    runtime_login: str,
) -> bool:
    """Tear down a full E2E run: runtime login, then database.

    Both steps are always attempted, even if the first fails, so a login-drop
    failure never hides a database left behind. Returns True only if both
    steps succeeded.
    """
    login_ok = True
    try:
        await drop_runtime_login(base_url, runtime_login)
    except Exception as e:
        print(f"✗ Failed to drop runtime login {runtime_login!r}: {e}", file=sys.stderr)
        login_ok = False

    db_ok = True
    try:
        await drop_postgres_database(base_url, database_name)
    except Exception as e:
        print(f"✗ Failed to drop database {database_name!r}: {e}", file=sys.stderr)
        db_ok = False

    return login_ok and db_ok


async def initialize_database(
    db_url: str,
    fixtures_path: Path,
    epoch_token: str,
) -> bool:
    """Initialize database with schema and fixtures.

    Args:
        db_url: Database URL
        fixtures_path: Path to fixtures JSON file
        epoch_token: Runtime write epoch token. `initialize_database()` activates the
            matching `runtime_write_epochs` row during fresh provisioning, so the real
            server (started with this token as `FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN`)
            can accept protected writes.

    Returns:
        True if successful, False otherwise
    """
    # Load fixtures
    with fixtures_path.open() as f:
        fixtures = json.load(f)

    await provision_test_capability_roles(_admin_url(db_url))

    # Create database manager
    db_manager = DatabaseManager(db_url)

    temp_settings = make_test_settings(db_url, epoch_token=epoch_token)
    database_provisioning_manager = create_database_provisioning_manager(db_manager, temp_settings)

    print("Initializing database schema...", file=sys.stderr)
    initialized_database = await database_provisioning_manager.initialize_database()
    if not initialized_database:
        print("✗ Failed to initialize database schema", file=sys.stderr)
        return False

    setup_db_manager = DatabaseManager(initialized_database.url)

    # Create users from fixtures
    print("Creating users from fixtures...", file=sys.stderr)
    success = await create_test_users_internal(setup_db_manager, fixtures)

    await setup_db_manager.close()

    if not success:
        print("✗ Failed to create users", file=sys.stderr)
        return False

    finalize_success = await database_provisioning_manager.finalize_database(initialized_database)
    if finalize_success:
        print("✅ Database initialized successfully!", file=sys.stderr)
        await db_manager.close()
        return True

    print("✗ Failed to finalize database initialization", file=sys.stderr)
    await db_manager.close()
    return False


async def create_test_users_internal(db_manager: DatabaseManager, fixtures: dict[str, Any]) -> bool:
    """Create test users from fixtures (internal helper).

    Args:
        db_manager: Database manager instance
        fixtures: Fixtures dictionary

    Returns:
        True if successful, False otherwise
    """
    # Initialize UseCase dependencies
    password_service_impl: PasswordServiceInterface = PasswordSecurityService()
    password_hasher = BoundedPasswordHasher(password_service_impl)
    password_service = PasswordDomainService(password_service_impl, password_hasher)

    # Create UnitOfWork for transaction management
    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    uow = SqlAlchemyUnitOfWork(session_factory)

    create_user_usecase = CreateUserUseCase(uow, password_service)

    # Create users from fixtures
    success_count = 0
    try:
        for user_data in fixtures["users"]:
            try:
                # Map role string to UserRole enum
                role = UserRole.ADMIN if user_data["role"] == "admin" else UserRole.USER

                usecase_request = CreateUserUseCaseRequest(
                    username=user_data["username"],
                    email=user_data.get("email"),
                    password=user_data["password"],
                    role=role,
                )

                await create_user_usecase.execute(usecase_request)
                print(f"✓ Created user: {user_data['username']} ({user_data['role']})", file=sys.stderr)
                success_count += 1
            except Exception as e:
                # If user already exists, skip it
                error_msg = str(e)
                if "userAlreadyExists" in error_msg or "already exists" in error_msg.lower():
                    print(f"ℹ User {user_data['username']} already exists, skipping...", file=sys.stderr)
                    success_count += 1
                else:
                    print(f"✗ Failed to create user {user_data['username']}: {e}", file=sys.stderr)
    finally:
        password_hasher.close()

    return success_count == len(fixtures["users"])


def main() -> int:
    """Main entry point for test database initialization."""
    parser = argparse.ArgumentParser(description="Initialize test database with fixtures for E2E tests")
    parser.add_argument("database_url", help="Database URL")
    parser.add_argument(
        "--fixtures",
        default=None,
        help="Path to fixtures JSON file (default: tests/e2e/fixtures.json)",
    )
    parser.add_argument(
        "--epoch-token",
        metavar="TOKEN",
        default=None,
        help=(
            "Runtime write epoch token to seed during --setup-run, matching the "
            "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN the server will start with"
        ),
    )
    parser.add_argument(
        "--setup-run",
        metavar="DB_NAME",
        default=None,
        help=(
            "Provision a full E2E run in one process: create DB_NAME, initialize its "
            "schema/fixtures, and provision a runtime login (requires --runtime-login "
            "and --epoch-token). Prints the runtime login's connection URL."
        ),
    )
    parser.add_argument(
        "--cleanup-run",
        metavar="DB_NAME",
        default=None,
        help=(
            "Tear down a full E2E run in one process: drop the runtime login and "
            "DB_NAME (requires --runtime-login). Both steps are attempted "
            "independently; exits non-zero if either fails."
        ),
    )
    parser.add_argument(
        "--runtime-login",
        metavar="LOGIN_NAME",
        default=None,
        help="Runtime login name paired with --setup-run or --cleanup-run",
    )
    args = parser.parse_args()
    database_url = require_provisioning_database_url(args.database_url, source_name="database_url argument")

    if args.setup_run:
        if not args.runtime_login or not args.epoch_token:
            print("Error: --setup-run requires --runtime-login and --epoch-token", file=sys.stderr)
            return 2
        fixtures_path = Path(args.fixtures) if args.fixtures else Path(__file__).parent / "fixtures.json"
        if not fixtures_path.exists():
            print(f"Error: Fixtures file not found: {fixtures_path}", file=sys.stderr)
            return 1
        try:
            runtime_url = asyncio.run(
                setup_e2e_run(
                    database_url,
                    fixtures_path,
                    database_name=args.setup_run,
                    runtime_login=args.runtime_login,
                    epoch_token=args.epoch_token,
                )
            )
        except Exception as e:
            print(f"✗ E2E setup failed: {e}", file=sys.stderr)
            return 1
        print(runtime_url)
        return 0

    if args.cleanup_run:
        if not args.runtime_login:
            print("Error: --cleanup-run requires --runtime-login", file=sys.stderr)
            return 2
        cleanup_ok = asyncio.run(
            cleanup_e2e_run(database_url, database_name=args.cleanup_run, runtime_login=args.runtime_login)
        )
        return 0 if cleanup_ok else 1

    print("Error: one of --setup-run or --cleanup-run is required", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
