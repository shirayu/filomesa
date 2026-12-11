"""Tests for scripts/tools/manual_ui_check_user.py's dev guard and credential file handling."""

import stat
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

import scripts.tools.manual_ui_check_user as manual_ui_check_user
from scripts.tools.manual_ui_check_user import (
    DEV_CONTAINER_HOSTNAME,
    MANUAL_UI_CHECK_USERNAME,
    ManualUiCheckUserCredentials,
    ManualUiCheckUserGuardError,
    check_dev_guard,
)

_DEV_DATABASE_URL = "postgresql+asyncpg://filomesa_runtime_app:pw@db:5432/filomesa"


def test_check_dev_guard_rejects_non_development_node_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_ENV", "production")
    monkeypatch.setattr("socket.gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    with pytest.raises(ManualUiCheckUserGuardError, match="NODE_ENV"):
        check_dev_guard(_DEV_DATABASE_URL)


def test_check_dev_guard_rejects_wrong_hostname(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.setattr("socket.gethostname", lambda: "some-other-host")
    with pytest.raises(ManualUiCheckUserGuardError, match="hostname"):
        check_dev_guard(_DEV_DATABASE_URL)


def test_check_dev_guard_rejects_non_dev_database_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.delenv("FILOMESA_DEV_COMPOSE_DB_HOST", raising=False)
    monkeypatch.setattr("socket.gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    with pytest.raises(ManualUiCheckUserGuardError, match="FILOMESA_DATABASE_URL"):
        check_dev_guard("postgresql+asyncpg://user:pw@prod-db.example.com:5432/filomesa")


def test_check_dev_guard_rejects_missing_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.delenv("FILOMESA_DEV_COMPOSE_DB_HOST", raising=False)
    monkeypatch.setattr("socket.gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    with pytest.raises(ManualUiCheckUserGuardError, match="FILOMESA_DATABASE_URL"):
        check_dev_guard(None)


def test_check_dev_guard_accepts_matching_dev_container(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.delenv("FILOMESA_DEV_COMPOSE_DB_HOST", raising=False)
    monkeypatch.setattr("socket.gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    check_dev_guard(_DEV_DATABASE_URL)


def test_check_dev_guard_honors_dev_compose_db_host_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """A non-compose deployment (e.g. CI) can declare its expected DB host explicitly."""
    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.setenv("FILOMESA_DEV_COMPOSE_DB_HOST", "localhost")
    monkeypatch.setattr("socket.gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    check_dev_guard("postgresql+asyncpg://filomesa_runtime_app:pw@localhost:5432/filomesa")
    with pytest.raises(ManualUiCheckUserGuardError, match="FILOMESA_DATABASE_URL"):
        check_dev_guard(_DEV_DATABASE_URL)


def test_runtime_delete_uow_has_the_cli_owner_and_command_registration() -> None:
    from filomesa.infrastructure.database.runtime_write_contract import RuntimeWriteCommandId, RuntimeWriteIssuerId

    uow = manual_ui_check_user._make_runtime_write_uow(
        MagicMock(engine=object()),
        SecretStr("test-runtime-write-token-000000000000000000000"),
    )

    assert uow.issuer_id is RuntimeWriteIssuerId.MANUAL_UI_CHECK_CLI
    assert uow.command_registration.command_id is RuntimeWriteCommandId.MANUAL_UI_CHECK_USER_DELETE
    assert uow.owner_proof.identity == "manual-ui-check-user-delete"


def test_write_credentials_is_atomic_and_mode_0600(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    state_dir = tmp_path / "nested" / "state"
    credentials_path = state_dir / "creds.json"
    monkeypatch.setattr(manual_ui_check_user, "MANUAL_UI_CHECK_STATE_DIR", state_dir)
    monkeypatch.setattr(manual_ui_check_user, "CREDENTIALS_PATH", credentials_path)

    manual_ui_check_user.write_credentials(
        ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password="s3cret!A1")
    )

    assert state_dir.exists()
    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
    assert credentials_path.exists()
    mode = stat.S_IMODE(credentials_path.stat().st_mode)
    assert mode == 0o600
    loaded = manual_ui_check_user.read_credentials()
    assert loaded is not None
    assert loaded.username == MANUAL_UI_CHECK_USERNAME
    assert loaded.password == "s3cret!A1"

    tmp_files = list(state_dir.glob("*.tmp"))
    assert tmp_files == []


def test_acquire_lock_creates_nested_state_dir_and_restricts_lock_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state_dir = tmp_path / "nested" / "state"
    lock_path = state_dir / "manual-ui-check-user.lock"
    state_dir.mkdir(parents=True)
    state_dir.chmod(0o755)
    monkeypatch.setattr(manual_ui_check_user, "MANUAL_UI_CHECK_STATE_DIR", state_dir)
    monkeypatch.setattr(manual_ui_check_user, "LOCK_PATH", lock_path)

    with manual_ui_check_user.acquire_lock():
        assert state_dir.exists()
        assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
        assert lock_path.exists()
        assert stat.S_IMODE(lock_path.stat().st_mode) == 0o600


def test_read_credentials_returns_none_when_absent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(manual_ui_check_user, "CREDENTIALS_PATH", tmp_path / "missing.json")
    assert manual_ui_check_user.read_credentials() is None


def test_delete_credentials_is_idempotent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    credentials_path = tmp_path / "creds.json"
    monkeypatch.setattr(manual_ui_check_user, "MANUAL_UI_CHECK_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(manual_ui_check_user, "CREDENTIALS_PATH", credentials_path)

    manual_ui_check_user.delete_credentials()
    manual_ui_check_user.write_credentials(
        ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password="s3cret!A1")
    )
    manual_ui_check_user.delete_credentials()
    assert not credentials_path.exists()
    manual_ui_check_user.delete_credentials()


def test_generated_password_always_satisfies_domain_strength_rules() -> None:
    from filomesa.domain.value_objects.user_credentials import ensure_password_strength

    for _ in range(200):
        ensure_password_strength(manual_ui_check_user._generate_strength_guaranteed_password())


def test_run_rejects_before_touching_database_or_credentials_on_guard_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failed dev guard must reject before any DatabaseManager or file mutation happens."""
    credentials_path = tmp_path / "creds.json"
    monkeypatch.setattr(manual_ui_check_user, "CREDENTIALS_PATH", credentials_path)
    monkeypatch.setenv("NODE_ENV", "production")
    monkeypatch.delenv(manual_ui_check_user.EnvVar.DATABASE_URL.value, raising=False)

    def _fail_if_called(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("DatabaseManager must not be constructed when the dev guard rejects")

    monkeypatch.setattr(manual_ui_check_user, "DatabaseManager", _fail_if_called)

    import asyncio

    return_code = asyncio.run(manual_ui_check_user._run("create"))

    assert return_code == 1
    assert not credentials_path.exists()
