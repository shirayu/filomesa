"""Behavioral coverage for setup and provisioning CLI commands."""

from __future__ import annotations

import argparse
import importlib
import json
import os
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.provisioning_backends import InitializedDatabase
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.presentation.cli.db import llm_provider_prompt
from filomesa.presentation.cli.db import provision as provision_module
from filomesa.presentation.cli.db.provision import ProvisionCommand
from filomesa.presentation.cli.setup import claim as claim_module
from filomesa.presentation.cli.setup import complete as complete_module
from filomesa.presentation.cli.setup.claim import SetupClaimCommand
from filomesa.presentation.cli.setup.complete import SetupCompleteCommand
from filomesa.presentation.cli.setup.server import SetupServerCommand
from filomesa.presentation.schemas.requests.setup import CompleteSetupRequest


@pytest.mark.parametrize(
    "extra_arguments",
    [
        ["--claim-token", "secret-token"],
        ["--admin-password", "secret-password"],
        ["secret-token"],
    ],
)
def test_setup_complete_parser_rejects_secret_arguments(extra_arguments: list[str]) -> None:
    parser = argparse.ArgumentParser()
    SetupCompleteCommand().add_arguments(parser)

    with pytest.raises(SystemExit):
        parser.parse_args(["postgresql+asyncpg://db/app", "--input-fd", "3", *extra_arguments])


def test_provider_url_prompt_covers_noninteractive_and_interactive_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = Namespace(
        llm_provider_base_url=None,
        llm_provider_model_management_url=None,
        admin_username="admin",
        admin_password="password",
    )
    assert llm_provider_prompt.resolve_llm_provider_urls(args) == (
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_BASE_URL,
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL,
    )

    console = MagicMock()
    console.get_input.side_effect = [" ", " "]
    monkeypatch.setattr(llm_provider_prompt, "rich_console", console)
    interactive_args = Namespace(
        llm_provider_base_url=None,
        llm_provider_model_management_url=None,
        admin_username=None,
        admin_password=None,
    )
    assert llm_provider_prompt.resolve_llm_provider_urls(interactive_args) == (
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_BASE_URL,
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL,
    )
    assert console.get_input.call_count == 2

    non_interactive_args = Namespace(
        llm_provider_base_url=None,
        llm_provider_model_management_url=None,
        non_interactive=True,
        admin_username=None,
        admin_password=None,
    )
    assert llm_provider_prompt.resolve_llm_provider_urls(non_interactive_args) == (
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_BASE_URL,
        llm_provider_prompt._DEFAULT_LLM_PROVIDER_MODEL_MANAGEMENT_URL,
    )


def test_provision_rejects_missing_or_invalid_epoch_token(monkeypatch: pytest.MonkeyPatch) -> None:
    command = ProvisionCommand()
    args = Namespace(
        database_url="postgresql+asyncpg://db/app", llm_provider_base_url=None, llm_provider_model_management_url=None
    )
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", raising=False)
    assert command.handle(args) is False

    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "short")
    assert command.handle(args) is False
    assert console.print_error.call_count == 2


@pytest.mark.parametrize("initialized", [None, InitializedDatabase(url="postgresql+asyncpg://db/app")])
def test_provision_closes_database_manager_and_returns_initialization_result(
    monkeypatch: pytest.MonkeyPatch,
    initialized: InitializedDatabase | None,
) -> None:
    db_manager = MagicMock()
    db_manager.close = AsyncMock()
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "a" * 43)
    monkeypatch.setattr(provision_module, "rich_console", MagicMock())
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=db_manager),
    )
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # CLI resolver is replaced by a test double
        provision_module,
        "resolve_llm_provider_urls",
        lambda _args: ("http://llm/v1", "http://llm"),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # CLI namespace is not inspected
    )
    settings = SimpleNamespace(database=SimpleNamespace(url="postgresql+asyncpg://db/app"))
    monkeypatch.setattr("filomesa.presentation.app_factory.create_schema_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(
        "filomesa.infrastructure.database.runtime_write_contract.runtime_write_epoch_from_token",
        MagicMock(),
    )
    monkeypatch.setattr(
        "filomesa.infrastructure.database.provisioning_backends.PostgreSQLProvisioningBackend.initialize_database",
        AsyncMock(return_value=initialized),
    )

    result = ProvisionCommand().handle(
        Namespace(
            database_url="postgresql+asyncpg://db/app",
            llm_provider_base_url=None,
            llm_provider_model_management_url=None,
        )
    )

    assert result is (initialized is not None)
    db_manager.close.assert_awaited_once_with()


def _setup_request() -> CompleteSetupRequest:
    return CompleteSetupRequest(
        claim_generation=1,
        claim_token=SecretStr("A" * 22),
        admin_username="admin",
        admin_password=SecretStr("Str0ng-Passw0rd!"),
    )


def test_setup_claim_command_prints_claim_and_closes_database(monkeypatch: pytest.MonkeyPatch) -> None:
    db_manager = MagicMock()
    db_manager.close = AsyncMock()
    token = SecretStr("A" * 22)

    class _UseCase:
        def __init__(self, _uow: object) -> None:
            pass

        async def execute(self, _request: object) -> SimpleNamespace:
            return SimpleNamespace(generation=4, token=token)

    database_manager = MagicMock(return_value=db_manager)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.setup.issue_claim"), "IssueSetupClaimUseCase", _UseCase
    )
    console = MagicMock()
    monkeypatch.setattr(claim_module, "rich_console", console)

    result = SetupClaimCommand().handle(Namespace(database_url="postgresql+asyncpg://db/app"))

    assert result is True
    db_manager.close.assert_awaited_once_with()
    console.print_plain.assert_called_once_with(f"4:{'A' * 22}", markup=False, highlight=False)


def test_setup_claim_command_maps_expected_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    db_manager = MagicMock()
    db_manager.close = AsyncMock()

    class _UseCase:
        def __init__(self, _uow: object) -> None:
            pass

        async def execute(self, _request: object) -> None:
            raise AppException(SetupErrorCode.INSTALLATION_ALREADY_COMPLETE, "already complete")

    database_manager = MagicMock(return_value=db_manager)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.setup.issue_claim"), "IssueSetupClaimUseCase", _UseCase
    )
    monkeypatch.setattr(claim_module, "rich_console", MagicMock())

    assert SetupClaimCommand().handle(Namespace(database_url="postgresql+asyncpg://db/app")) is False
    db_manager.close.assert_awaited_once_with()


def test_setup_claim_command_reads_database_url_from_owner_only_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    db_manager = MagicMock()
    db_manager.close = AsyncMock()
    database_url_file = tmp_path / "database-url"
    database_url_file.write_text("postgresql+asyncpg://db/app")
    database_url_file.chmod(0o600)

    class _UseCase:
        def __init__(self, _uow: object) -> None:
            pass

        async def execute(self, _request: object) -> SimpleNamespace:
            return SimpleNamespace(generation=4, token=SecretStr("A" * 22))

    database_manager = MagicMock(return_value=db_manager)
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"), "DatabaseManager", database_manager
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.setup.issue_claim"), "IssueSetupClaimUseCase", _UseCase
    )
    monkeypatch.setattr(claim_module, "rich_console", MagicMock())

    result = SetupClaimCommand().handle(Namespace(database_url_file=database_url_file))

    assert result is True
    database_manager.assert_called_once_with("postgresql+asyncpg://db/app")
    db_manager.close.assert_awaited_once_with()


def test_setup_claim_uow_factory_binds_the_database_engine() -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    db_manager = MagicMock()
    uow = claim_module._create_operator_uow(db_manager)
    assert isinstance(uow._session_factory(), AsyncSession)


def test_setup_complete_reads_valid_invalid_and_unreadable_input() -> None:
    command = SetupCompleteCommand()
    payload = json.dumps(
        {
            "claim_generation": 1,
            "claim_token": "A" * 22,
            "admin_username": "admin",
            "admin_password": "Str0ng-Passw0rd!",
        }
    )
    read_fd, write_fd = os.pipe()
    os.write(write_fd, payload.encode())
    os.close(write_fd)
    parsed = command._read_request(read_fd)
    assert parsed is not None
    assert parsed.claim_token.get_secret_value() == "A" * 22
    assert parsed.admin_password.get_secret_value() == "Str0ng-Passw0rd!"

    console = MagicMock()
    original_console = complete_module.rich_console
    complete_module.rich_console = console
    try:
        read_fd, write_fd = os.pipe()
        os.write(write_fd, b"not-json")
        os.close(write_fd)
        assert command._read_request(read_fd) is None
        assert command._read_request(read_fd) is None
    finally:
        complete_module.rich_console = original_console


def test_setup_complete_returns_false_when_request_input_is_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    command = SetupCompleteCommand()
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a test double
        command,
        "_read_request",
        lambda _fd: None,  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # invalid input branch does not inspect the fd
    )
    assert command.handle(Namespace(database_url="postgresql+asyncpg://db/app", input_fd=0)) is False


@pytest.mark.parametrize("outcome", [True, False])
def test_setup_complete_command_handles_success_and_expected_failure(
    monkeypatch: pytest.MonkeyPatch,
    outcome: bool,
) -> None:
    db_manager = MagicMock()
    db_manager.close = AsyncMock()
    hasher = MagicMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=db_manager),
    )
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.security.password_hasher"),
        "BoundedPasswordHasher",
        MagicMock(return_value=hasher),
    )
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a test double
        complete_module.SetupCompleteCommand,
        "_read_request",
        lambda _self, _fd: _setup_request(),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # command method is replaced for branch coverage
    )

    class _UseCase:
        def __init__(self, _uow: SqlAlchemyUnitOfWork, _password_service: object) -> None:
            _uow._session_factory()

        async def execute(self, _request: object) -> SimpleNamespace:
            if not outcome:
                raise AppException(SetupErrorCode.CLAIM_REJECTED, "completion failed")
            return SimpleNamespace(admin_username="admin")

    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.setup.complete_setup"), "CompleteSetupUseCase", _UseCase
    )
    monkeypatch.setattr(complete_module, "rich_console", MagicMock())

    assert SetupCompleteCommand().handle(Namespace(database_url="postgresql+asyncpg://db/app", input_fd=0)) is outcome
    hasher.close.assert_called_once_with()
    db_manager.close.assert_awaited_once_with()


def test_setup_server_command_add_arguments_and_handles_server_stop(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import argparse

    parser = argparse.ArgumentParser()
    SetupServerCommand().add_arguments(parser)
    args = parser.parse_args(["postgresql+asyncpg://db/app", "--static-dir", str(tmp_path)])

    server = MagicMock()
    server.run.side_effect = KeyboardInterrupt
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a test double
        "filomesa.presentation.setup_server.app_factory.create_setup_app",
        lambda **_: SimpleNamespace(state=SimpleNamespace()),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # fake server app
    )
    monkeypatch.setattr("uvicorn.Config", MagicMock())
    monkeypatch.setattr("uvicorn.Server", MagicMock(return_value=server))
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.rich_console", MagicMock())

    assert SetupServerCommand().handle(args) is True
    server.run.assert_called_once_with()


def test_setup_server_command_returns_after_normal_server_exit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import argparse

    parser = argparse.ArgumentParser()
    SetupServerCommand().add_arguments(parser)
    args = parser.parse_args(["postgresql+asyncpg://db/app", "--static-dir", str(tmp_path)])
    server = MagicMock()
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a test double
        "filomesa.presentation.setup_server.app_factory.create_setup_app",
        lambda **_: SimpleNamespace(state=SimpleNamespace()),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # fake server app
    )
    monkeypatch.setattr("uvicorn.Config", MagicMock())
    monkeypatch.setattr("uvicorn.Server", MagicMock(return_value=server))
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.rich_console", MagicMock())

    assert SetupServerCommand().handle(args) is True
