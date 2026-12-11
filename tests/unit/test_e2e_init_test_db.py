from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.e2e import init_test_db


class _FakeDatabaseManager:
    def __init__(self, url: str) -> None:
        self.url = url

    async def close(self) -> None:
        pass


class _FakeDatabaseProvisioningManager:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    async def initialize_database(self) -> SimpleNamespace:
        self._events.append("initialize-migration")
        return SimpleNamespace(url="postgresql+asyncpg://user:password@localhost:5432/e2e_test")

    async def finalize_database(self, initialized_database: SimpleNamespace) -> bool:
        self._events.append("finalize-migration")
        return True


@pytest.mark.asyncio
async def test_initialize_database_provisions_capability_roles_before_migration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    fixtures_path = Path(__file__).parents[1] / "e2e" / "fixtures.json"

    async def provision_roles(admin_url: str) -> None:
        events.append(f"provision:{admin_url}")

    async def create_users(db_manager: _FakeDatabaseManager, fixtures: dict[str, Any]) -> bool:
        events.append("create-users")
        return True

    def make_settings(db_url: str, *, epoch_token: str) -> object:
        return object()

    def create_database_provisioning_manager(db_manager: object, settings: object) -> _FakeDatabaseProvisioningManager:
        return _FakeDatabaseProvisioningManager(events)

    monkeypatch.setattr(init_test_db, "provision_test_capability_roles", provision_roles)
    monkeypatch.setattr(init_test_db, "DatabaseManager", _FakeDatabaseManager)
    monkeypatch.setattr(init_test_db, "make_test_settings", make_settings)
    monkeypatch.setattr(init_test_db, "create_test_users_internal", create_users)
    monkeypatch.setattr(init_test_db, "create_database_provisioning_manager", create_database_provisioning_manager)

    success = await init_test_db.initialize_database(
        "postgresql+asyncpg://postgres:password@localhost:5432/e2e_test",
        fixtures_path,
        "epoch-token",
    )

    assert success is True
    assert events == [
        "provision:postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        "initialize-migration",
        "create-users",
        "finalize-migration",
    ]


def test_setup_run_cli_prints_only_the_runtime_url_to_stdout(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression: `--setup-run` composes `initialize_database`'s real progress prints
    (schema/user/finalize messages) into the same process as the final runtime URL print.
    `run_e2e.sh` captures stdout via command substitution to get that URL; any progress
    print that is not routed to stderr corrupts the captured connection string.
    """
    events: list[str] = []

    async def provision_roles(admin_url: str) -> None:
        events.append(f"provision-roles:{admin_url}")

    async def create_users(db_manager: _FakeDatabaseManager, fixtures: dict[str, Any]) -> bool:
        events.append("create-users")
        return True

    def make_settings(db_url: str, *, epoch_token: str) -> object:
        return object()

    def create_database_provisioning_manager(db_manager: object, settings: object) -> _FakeDatabaseProvisioningManager:
        return _FakeDatabaseProvisioningManager(events)

    async def create_db(base_url: str, database_name: str) -> None:
        events.append(f"create-db:{database_name}")

    async def provision_login(base_url: str, login: str) -> str:
        events.append(f"provision-login:{login}")
        return "postgresql+asyncpg://runtime-login:pw@localhost:5432/e2e_test"

    monkeypatch.setattr(init_test_db, "provision_test_capability_roles", provision_roles)
    monkeypatch.setattr(init_test_db, "DatabaseManager", _FakeDatabaseManager)
    monkeypatch.setattr(init_test_db, "make_test_settings", make_settings)
    monkeypatch.setattr(init_test_db, "create_test_users_internal", create_users)
    monkeypatch.setattr(init_test_db, "create_database_provisioning_manager", create_database_provisioning_manager)
    monkeypatch.setattr(init_test_db, "create_postgres_database", create_db)
    monkeypatch.setattr(init_test_db, "provision_runtime_login", provision_login)
    monkeypatch.setattr(
        "sys.argv",
        [
            "init_test_db.py",
            "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
            "--setup-run",
            "e2e_test",
            "--runtime-login",
            "runtime-login",
            "--epoch-token",
            "epoch-token",
        ],
    )

    exit_code = init_test_db.main()

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == "postgresql+asyncpg://runtime-login:pw@localhost:5432/e2e_test\n"


@pytest.mark.asyncio
async def test_setup_e2e_run_composes_create_initialize_and_provision_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stage 2: the composite setup operation replaces three separate subprocess calls."""
    events: list[tuple[str, ...]] = []

    async def create_db(base_url: str, database_name: str) -> None:
        events.append(("create-db", base_url, database_name))

    async def initialize(db_url: str, fixtures_path: Path, epoch_token: str) -> bool:
        events.append(("initialize", db_url, str(fixtures_path), epoch_token))
        return True

    async def provision(base_url: str, login: str) -> str:
        events.append(("provision", base_url, login))
        return "postgresql+asyncpg://runtime-login:pw@localhost:5432/e2e_test"

    monkeypatch.setattr(init_test_db, "create_postgres_database", create_db)
    monkeypatch.setattr(init_test_db, "initialize_database", initialize)
    monkeypatch.setattr(init_test_db, "provision_runtime_login", provision)

    fixtures_path = Path(__file__).parents[1] / "e2e" / "fixtures.json"
    result = await init_test_db.setup_e2e_run(
        "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        fixtures_path,
        database_name="e2e_test",
        runtime_login="runtime-login",
        epoch_token="epoch-token",
    )

    assert result == "postgresql+asyncpg://runtime-login:pw@localhost:5432/e2e_test"
    assert events == [
        ("create-db", "postgresql+asyncpg://postgres:password@localhost:5432/postgres", "e2e_test"),
        (
            "initialize",
            "postgresql+asyncpg://postgres:password@localhost:5432/e2e_test",
            str(fixtures_path),
            "epoch-token",
        ),
        ("provision", "postgresql+asyncpg://postgres:password@localhost:5432/e2e_test", "runtime-login"),
    ]


@pytest.mark.asyncio
async def test_setup_e2e_run_raises_when_schema_initialization_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed schema/fixture step must fail closed with a diagnostic, not silently continue to login provisioning."""
    provision_called = False

    async def create_db(base_url: str, database_name: str) -> None:
        return None

    async def initialize(db_url: str, fixtures_path: Path, epoch_token: str) -> bool:
        return False

    async def provision(base_url: str, login: str) -> str:
        nonlocal provision_called
        provision_called = True
        return "unused"

    monkeypatch.setattr(init_test_db, "create_postgres_database", create_db)
    monkeypatch.setattr(init_test_db, "initialize_database", initialize)
    monkeypatch.setattr(init_test_db, "provision_runtime_login", provision)

    fixtures_path = Path(__file__).parents[1] / "e2e" / "fixtures.json"
    with pytest.raises(RuntimeError, match="e2e_test"):
        await init_test_db.setup_e2e_run(
            "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
            fixtures_path,
            database_name="e2e_test",
            runtime_login="runtime-login",
            epoch_token="epoch-token",
        )

    assert provision_called is False


@pytest.mark.asyncio
async def test_setup_e2e_run_stops_when_database_creation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """A database creation failure must stop the composite setup before later steps."""
    events: list[str] = []

    async def create_db(base_url: str, database_name: str) -> None:
        events.append("create-db")
        raise RuntimeError("database creation failed")

    async def initialize(db_url: str, fixtures_path: Path, epoch_token: str) -> bool:
        events.append("initialize")
        return True

    async def provision(base_url: str, login: str) -> str:
        events.append("provision")
        return "unused"

    monkeypatch.setattr(init_test_db, "create_postgres_database", create_db)
    monkeypatch.setattr(init_test_db, "initialize_database", initialize)
    monkeypatch.setattr(init_test_db, "provision_runtime_login", provision)

    fixtures_path = Path(__file__).parents[1] / "e2e" / "fixtures.json"
    with pytest.raises(RuntimeError, match="database creation failed"):
        await init_test_db.setup_e2e_run(
            "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
            fixtures_path,
            database_name="e2e_test",
            runtime_login="runtime-login",
            epoch_token="epoch-token",
        )

    assert events == ["create-db"]


@pytest.mark.asyncio
async def test_setup_e2e_run_propagates_runtime_login_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """A runtime-login failure must fail the composite setup after initialization."""
    events: list[str] = []

    async def create_db(base_url: str, database_name: str) -> None:
        events.append("create-db")

    async def initialize(db_url: str, fixtures_path: Path, epoch_token: str) -> bool:
        events.append("initialize")
        return True

    async def provision(base_url: str, login: str) -> str:
        events.append("provision")
        raise RuntimeError("runtime login provisioning failed")

    monkeypatch.setattr(init_test_db, "create_postgres_database", create_db)
    monkeypatch.setattr(init_test_db, "initialize_database", initialize)
    monkeypatch.setattr(init_test_db, "provision_runtime_login", provision)

    fixtures_path = Path(__file__).parents[1] / "e2e" / "fixtures.json"
    with pytest.raises(RuntimeError, match="runtime login provisioning failed"):
        await init_test_db.setup_e2e_run(
            "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
            fixtures_path,
            database_name="e2e_test",
            runtime_login="runtime-login",
            epoch_token="epoch-token",
        )

    assert events == ["create-db", "initialize", "provision"]


def test_setup_run_returns_non_zero_when_runtime_login_provisioning_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The setup CLI must convert a composite setup exception into a failed command."""

    async def failing_setup(*args: object, **kwargs: object) -> str:
        raise RuntimeError("runtime login provisioning failed")

    monkeypatch.setattr(init_test_db, "setup_e2e_run", failing_setup)
    monkeypatch.setattr(
        "sys.argv",
        [
            "init_test_db.py",
            "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
            "--setup-run",
            "e2e_test",
            "--runtime-login",
            "runtime-login",
            "--epoch-token",
            "epoch-token",
        ],
    )

    exit_code = init_test_db.main()

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "E2E setup failed: runtime login provisioning failed" in captured.err


@pytest.mark.asyncio
async def test_cleanup_e2e_run_attempts_db_drop_after_login_drop_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Independent-cleanup contract: a failed login drop must not prevent the database drop attempt."""
    events: list[str] = []

    async def drop_login(base_url: str, login: str) -> None:
        events.append("drop-login")
        raise RuntimeError("login drop failed")

    async def drop_db(base_url: str, database_name: str) -> None:
        events.append("drop-db")

    monkeypatch.setattr(init_test_db, "drop_runtime_login", drop_login)
    monkeypatch.setattr(init_test_db, "drop_postgres_database", drop_db)

    result = await init_test_db.cleanup_e2e_run(
        "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        database_name="e2e_test",
        runtime_login="runtime-login",
    )

    assert result is False
    assert events == ["drop-login", "drop-db"]


@pytest.mark.asyncio
async def test_cleanup_e2e_run_still_attempts_login_drop_when_db_drop_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reverse independent-cleanup case: a failed database drop must not skip the login drop."""
    events: list[str] = []

    async def drop_login(base_url: str, login: str) -> None:
        events.append("drop-login")

    async def drop_db(base_url: str, database_name: str) -> None:
        events.append("drop-db")
        raise RuntimeError("db drop failed")

    monkeypatch.setattr(init_test_db, "drop_runtime_login", drop_login)
    monkeypatch.setattr(init_test_db, "drop_postgres_database", drop_db)

    result = await init_test_db.cleanup_e2e_run(
        "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        database_name="e2e_test",
        runtime_login="runtime-login",
    )

    assert result is False
    assert events == ["drop-login", "drop-db"]


@pytest.mark.asyncio
async def test_cleanup_e2e_run_succeeds_when_both_steps_succeed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def drop_login(base_url: str, login: str) -> None:
        return None

    async def drop_db(base_url: str, database_name: str) -> None:
        return None

    monkeypatch.setattr(init_test_db, "drop_runtime_login", drop_login)
    monkeypatch.setattr(init_test_db, "drop_postgres_database", drop_db)

    result = await init_test_db.cleanup_e2e_run(
        "postgresql+asyncpg://postgres:password@localhost:5432/postgres",
        database_name="e2e_test",
        runtime_login="runtime-login",
    )

    assert result is True
