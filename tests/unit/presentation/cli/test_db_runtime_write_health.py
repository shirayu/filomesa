"""Runtime write epoch readiness CLI tests."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from filomesa.presentation.cli.db import runtime_write_health as command_module
from filomesa.presentation.cli.db.runtime_write_health import RuntimeWriteHealthCommand
from filomesa.presentation.cli.main import CLI

_TOKEN = "cli-runtime-write-token-000000000000000000000000"


@pytest.fixture(autouse=True)
def _clear_runtime_write_token_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", raising=False)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", raising=False)


def _result(status: RuntimeWriteEpochReadinessStatus) -> RuntimeWriteEpochReadiness:
    return RuntimeWriteEpochReadiness(
        status=status,
        active_epoch_id=UUID("00000000-0000-0000-0000-000000000123"),
        release_identity="release-a",
        release_generation=4,
    )


def test_runtime_write_health_command_is_registered() -> None:
    args = CLI().create_parser().parse_args(["db", "runtime-write-health"])

    assert args.command == "db"
    assert args.db_command == "runtime-write-health"
    assert args.requires_database is True


def test_runtime_write_health_success_prints_secret_free_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_check(database_url: str, *, epoch_token: SecretStr) -> RuntimeWriteEpochReadiness:
        assert database_url == "postgresql+asyncpg://owner:secret@db:5432/filomesa"
        assert epoch_token.get_secret_value() == _TOKEN
        return _result(RuntimeWriteEpochReadinessStatus.MATCH)

    console = MagicMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", _TOKEN)
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_write_epoch_readiness.check_runtime_write_epoch_readiness", fake_check
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(
        Namespace(database_url="postgresql+asyncpg://owner:secret@db:5432/filomesa")
    )

    assert ok is True
    console.print_success.assert_called_once()
    rendered = "\n".join(str(call) for call in console.method_calls)
    assert "release-a" in rendered
    assert "00000000-0000-0000-0000-000000000123" in rendered
    assert _TOKEN not in rendered
    assert "secret" not in rendered


@pytest.mark.parametrize(
    ("status", "expected_text"),
    (
        (RuntimeWriteEpochReadinessStatus.MISSING, "No active runtime write epoch"),
        (RuntimeWriteEpochReadinessStatus.MISMATCH, "does not match"),
    ),
)
def test_runtime_write_health_failure_prints_remediation_without_secret(
    monkeypatch: pytest.MonkeyPatch,
    status: RuntimeWriteEpochReadinessStatus,
    expected_text: str,
) -> None:
    async def fake_check(database_url: str, *, epoch_token: SecretStr) -> RuntimeWriteEpochReadiness:
        del database_url, epoch_token
        return _result(status)

    console = MagicMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", _TOKEN)
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_write_epoch_readiness.check_runtime_write_epoch_readiness", fake_check
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is False
    console.print_error.assert_called_once()
    message = console.print_error.call_args.args[0]
    assert expected_text in message
    assert "`task db:check:runtime-write`" in message
    assert "`task db:cutover`" in message
    assert _TOKEN not in message
    assert "secret" not in message


def test_runtime_write_health_unavailable_prints_remediation_without_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_check(database_url: str, *, epoch_token: SecretStr) -> RuntimeWriteEpochReadiness:
        del database_url, epoch_token
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "Restore the current database artifacts with the provisioning owner, then rerun "
            "`task db:check:runtime-write`.",
        )

    console = MagicMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", _TOKEN)
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_write_epoch_readiness.check_runtime_write_epoch_readiness", fake_check
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is False
    message = console.print_error.call_args.args[0]
    assert "current database artifacts" in message
    assert "`task db:check:runtime-write`" in message


def test_runtime_write_health_missing_epoch_token_fails_before_database_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console = MagicMock()
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", raising=False)
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is False
    console.print_error.assert_called_once()
    message = console.print_error.call_args.args[0]
    assert "required for runtime write readiness" in message
    assert _TOKEN not in message
    assert "secret" not in message


def test_runtime_write_health_reads_epoch_token_from_owner_only_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def fake_check(database_url: str, *, epoch_token: SecretStr) -> RuntimeWriteEpochReadiness:
        assert database_url == "postgresql+asyncpg://owner:secret@db/db"
        assert epoch_token.get_secret_value() == _TOKEN
        return _result(RuntimeWriteEpochReadinessStatus.MATCH)

    token_file = tmp_path / "runtime-write-token"
    token_file.write_text(_TOKEN, encoding="utf-8")
    token_file.chmod(0o600)
    console = MagicMock()
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", raising=False)
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", str(token_file))
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_write_epoch_readiness.check_runtime_write_epoch_readiness", fake_check
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is True
    console.print_success.assert_called_once()


def test_runtime_write_health_rejects_value_and_file_together(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", _TOKEN)
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", "runtime-write-token")
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is False
    message = console.print_error.call_args.args[0]
    assert "either a value or a file" in message


def test_runtime_write_health_reports_token_file_read_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", "runtime-write-token")
    monkeypatch.setattr(
        command_module,
        "read_owner_only_value",
        MagicMock(side_effect=AppException(DatabaseErrorCode.QUERY_ERROR, "token file is unreadable")),
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    ok = RuntimeWriteHealthCommand().handle(Namespace(database_url="postgresql+asyncpg://owner:secret@db/db"))

    assert ok is False
    assert "token file is unreadable" in console.print_error.call_args.args[0]
