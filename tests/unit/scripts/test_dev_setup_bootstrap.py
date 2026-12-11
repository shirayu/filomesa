"""Tests for the idempotent development setup bootstrap."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

import scripts.tools.dev_setup_bootstrap as bootstrap
from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException


def test_resolve_database_urls_reads_operator_and_runtime_url_files(tmp_path: Path) -> None:
    operator_url_file = tmp_path / "operator-url"
    operator_url_file.write_text(
        "postgresql+asyncpg://filomesa_operator_app:password@db:5432/filomesa",
        encoding="utf-8",
    )
    operator_url_file.chmod(0o600)
    runtime_url_file = tmp_path / "runtime-url"
    runtime_url_file.write_text(
        "postgresql+asyncpg://filomesa_runtime_app:password@db:5432/filomesa",
        encoding="utf-8",
    )
    runtime_url_file.chmod(0o600)

    args = argparse.Namespace(
        database_url=None,
        database_url_file=operator_url_file,
        runtime_database_url_file=runtime_url_file,
    )

    assert bootstrap._resolve_database_urls(args) == (
        operator_url_file.read_text(encoding="utf-8"),
        runtime_url_file.read_text(encoding="utf-8"),
    )


class _FakeDatabaseManager:
    closed = False

    def __init__(self, _database_url: str) -> None:
        self.engine = object()

    async def close(self) -> None:
        self.closed = True


class _FakeHasher:
    def __init__(self, _security_service: object) -> None:
        pass

    def close(self) -> None:
        pass


class _AlreadyCompleteClaimUseCase:
    def __init__(self, _unit_of_work: object) -> None:
        pass

    async def execute(self, _request: object) -> None:
        raise AppException(SetupErrorCode.INSTALLATION_ALREADY_COMPLETE)


@pytest.mark.asyncio
async def test_bootstrap_skips_admin_setup_when_installation_is_complete(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    database_manager = _FakeDatabaseManager("unused")
    runtime_url_file = tmp_path / "runtime-url"
    runtime_url_file.write_text("postgresql+asyncpg://runtime:password@db:5432/filomesa", encoding="utf-8")
    runtime_url_file.chmod(0o600)

    def create_database_manager(_url: str) -> _FakeDatabaseManager:
        return database_manager

    monkeypatch.setattr(bootstrap, "DatabaseManager", create_database_manager)
    monkeypatch.setattr(bootstrap, "BoundedPasswordHasher", _FakeHasher)
    monkeypatch.setattr(bootstrap, "IssueSetupClaimUseCase", _AlreadyCompleteClaimUseCase)

    await bootstrap._bootstrap(
        argparse.Namespace(
            database_url="postgresql+asyncpg://unused",
            runtime_database_url_file=runtime_url_file,
            admin_username="admin",
            admin_email=None,
            admin_password=None,
        )
    )

    assert database_manager.closed
    assert "already complete" in capsys.readouterr().out
