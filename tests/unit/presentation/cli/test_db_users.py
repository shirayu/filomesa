"""Tests for operator database user recovery commands."""

import getpass as getpass_module
import importlib
import io
from argparse import ArgumentParser, Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.db import users as command_module
from filomesa.presentation.cli.db.users import ResetUserPasswordCommand
from filomesa.usecase.auth.reset_password import ResetPasswordUseCaseRequest


def test_reset_password_parser_requires_username_and_defaults_to_operator_url_file() -> None:
    parser = ArgumentParser()
    ResetUserPasswordCommand().add_arguments(parser)

    args = parser.parse_args(["admin"])

    assert args.username == "admin"
    assert args.operator_database_url_file == Path("/run/filomesa-provisioning/database/operator/database-url")


def test_reset_password_prompts_twice_and_never_prints_password(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    url_file = tmp_path / "operator-url"
    url_file.write_text("postgresql+asyncpg://operator:secret@db/filomesa", encoding="utf-8")
    url_file.chmod(0o600)
    prompts: list[str] = []
    passwords = iter(("NewPassword456!", "NewPassword456!"))
    request_values: dict[str, object] = {}

    def fake_getpass(prompt: str) -> str:
        prompts.append(prompt)
        return next(passwords)

    class FakeUseCase:
        def __init__(self, uow: object, password_service: object) -> None:
            del uow, password_service

        async def execute(self, request: ResetPasswordUseCaseRequest) -> SimpleNamespace:
            request_values.update(request.model_dump())
            return SimpleNamespace(username="admin")

    class FakeDatabaseManager:
        def __init__(self, url: str) -> None:
            assert url == "postgresql+asyncpg://operator:secret@db/filomesa"

        async def close(self) -> None:
            return None

    def fake_create_operator_uow(manager: object) -> object:
        del manager
        return object()

    console = MagicMock()
    monkeypatch.setattr(command_module, "getpass", fake_getpass)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", FakeDatabaseManager
    )
    monkeypatch.setattr(command_module, "_create_operator_uow", fake_create_operator_uow)
    monkeypatch.setattr(importlib.import_module("filomesa.usecase.auth"), "ResetPasswordUseCase", FakeUseCase)
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=url_file))

    assert result is True
    assert prompts == ["New password: ", "Confirm new password: "]
    assert request_values == {"username": "admin", "new_password": "NewPassword456!"}
    assert "NewPassword456!" not in repr(console.mock_calls)
    console.print_success.assert_called_once_with("Password reset completed for admin.")
    console.print_error.assert_not_called()


def test_reset_password_mismatch_stops_before_database_connection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    url_file = tmp_path / "operator-url"
    url_file.write_text("postgresql+asyncpg://operator:secret@db/filomesa", encoding="utf-8")
    url_file.chmod(0o600)
    passwords = iter(("NewPassword456!", "OtherPassword456!"))
    console = MagicMock()
    database_manager = MagicMock(side_effect=AssertionError("database must not be opened"))

    def fake_getpass(_prompt: str) -> str:
        return next(passwords)

    monkeypatch.setattr(command_module, "getpass", fake_getpass)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=url_file))

    assert result is False
    database_manager.assert_not_called()
    console.print_error.assert_called_once_with("Passwords do not match.", title="Password Reset Failed")


@pytest.mark.parametrize("failed_prompt", (1, 2))
def test_reset_password_rejects_echo_fallback_before_reading_or_database_access(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    failed_prompt: int,
) -> None:
    url_file = tmp_path / "operator-url"
    url_file.write_text("postgresql+asyncpg://operator:secret@db/filomesa", encoding="utf-8")
    url_file.chmod(0o600)
    fallback_stream = io.StringIO()
    raw_input = MagicMock(side_effect=AssertionError("fallback must not read password"))
    database_manager = MagicMock(side_effect=AssertionError("database must not be opened"))
    console = MagicMock()
    prompt_count = 0

    def fail_tty_open(*_args: object) -> int:
        raise OSError("terminal unavailable")

    def prompt_with_fallback(prompt: str) -> str:
        nonlocal prompt_count
        prompt_count += 1
        if prompt_count == failed_prompt:
            with monkeypatch.context() as terminal_patch:
                terminal_patch.setattr("getpass.os.open", fail_tty_open)
                terminal_patch.setattr("sys.stdin", io.StringIO("NewPassword456!\n"))
                return getpass_module.getpass(prompt, stream=fallback_stream)
        return "NewPassword456!"

    monkeypatch.setattr(command_module, "getpass", prompt_with_fallback)
    monkeypatch.setattr(getpass_module, "_raw_input", raw_input)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=url_file))

    assert result is False
    assert prompt_count == failed_prompt
    raw_input.assert_not_called()
    database_manager.assert_not_called()
    assert fallback_stream.getvalue() == ""
    assert "NewPassword456!" not in repr(console.mock_calls)
    console.print_error.assert_called_once_with(
        "Hidden password input is unavailable. Use a terminal that supports echo-free input.",
        title="Password Reset Failed",
    )
    console.print_success.assert_not_called()


def _write_url_file(tmp_path: Path) -> Path:
    url_file = tmp_path / "operator-url"
    url_file.write_text("postgresql+asyncpg://operator:secret@db/filomesa", encoding="utf-8")
    url_file.chmod(0o600)
    return url_file


def test_create_operator_uow_builds_sessions_from_the_manager_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = object()
    session = object()
    session_class = MagicMock(return_value=session)
    captured: dict[str, object] = {}

    def fake_uow(session_factory: object) -> str:
        captured["factory"] = session_factory
        return "uow"

    monkeypatch.setattr("sqlalchemy.ext.asyncio.AsyncSession", session_class)
    monkeypatch.setattr("filomesa.infrastructure.database.unit_of_work.OperatorUnitOfWork", fake_uow)

    result = command_module._create_operator_uow(SimpleNamespace(engine=engine))  # pyright: ignore[reportArgumentType]  # minimal manager stub exposing only the engine

    assert result == "uow"
    factory = captured["factory"]
    assert callable(factory)
    assert factory() is session
    session_class.assert_called_once_with(engine)


def test_reset_password_reports_unusable_operator_url_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing"
    getpass_mock = MagicMock(side_effect=AssertionError("must not prompt"))
    printed: list[tuple[Exception, str]] = []

    def record_error(exc: Exception, *, title: str) -> None:
        printed.append((exc, title))

    monkeypatch.setattr(command_module, "getpass", getpass_mock)
    monkeypatch.setattr(command_module, "print_cli_error", record_error)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=missing))

    assert result is False
    getpass_mock.assert_not_called()
    assert len(printed) == 1
    assert printed[0][1] == "Password Reset Failed"


@pytest.mark.parametrize("interrupt", (EOFError, KeyboardInterrupt))
def test_reset_password_cancelled_prompt_stops_before_database_access(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    interrupt: type[BaseException],
) -> None:
    url_file = _write_url_file(tmp_path)
    console = MagicMock()
    database_manager = MagicMock(side_effect=AssertionError("database must not be opened"))

    def cancelled(_prompt: str) -> str:
        raise interrupt

    monkeypatch.setattr(command_module, "getpass", cancelled)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=url_file))

    assert result is False
    database_manager.assert_not_called()
    console.print_error.assert_called_once_with("Password reset cancelled.", title="Password Reset Failed")


def test_reset_password_reports_use_case_failure_and_releases_resources(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    url_file = _write_url_file(tmp_path)
    failure = AppException(ServerErrorCode.CONFIGURATION_ERROR, message="boom")
    closed: list[str] = []
    printed: list[tuple[Exception, str]] = []
    console = MagicMock()

    class FailingUseCase:
        def __init__(self, uow: object, password_service: object) -> None:
            del uow, password_service

        async def execute(self, request: ResetPasswordUseCaseRequest) -> SimpleNamespace:
            del request
            raise failure

    class FakeDatabaseManager:
        def __init__(self, url: str) -> None:
            del url

        async def close(self) -> None:
            closed.append("db")

    class FakeHasher:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            closed.append("hasher")

    def fake_getpass(_prompt: str) -> str:
        return "NewPassword456!"

    def record_error(exc: Exception, *, title: str) -> None:
        printed.append((exc, title))

    def fake_create_operator_uow(_manager: object) -> object:
        return object()

    monkeypatch.setattr(command_module, "getpass", fake_getpass)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", FakeDatabaseManager
    )
    monkeypatch.setattr(command_module, "BoundedPasswordHasher", FakeHasher)
    monkeypatch.setattr(command_module, "_create_operator_uow", fake_create_operator_uow)
    monkeypatch.setattr(importlib.import_module("filomesa.usecase.auth"), "ResetPasswordUseCase", FailingUseCase)
    monkeypatch.setattr(command_module, "print_cli_error", record_error)
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ResetUserPasswordCommand().handle(Namespace(username="admin", operator_database_url_file=url_file))

    assert result is False
    assert printed == [(failure, "Password Reset Failed")]
    assert sorted(closed) == ["db", "hasher"]
    console.print_success.assert_not_called()
