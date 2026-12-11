import importlib
import json
from argparse import Namespace
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.domain.value_objects.system_config import (
    AuthSettings,
    CorsSettings,
    HttpsOrigin,
    LLMProviderSettings,
    SystemConfig,
)
from filomesa.presentation.cli.db import server_config as db_server_config
from filomesa.usecase.system_config import GetSystemConfigUseCaseResponse


@pytest.fixture
def console(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    value = MagicMock()
    monkeypatch.setattr(db_server_config, "rich_console", value)
    return value


def test_show_uses_database_only_and_redacts_secrets(
    monkeypatch: pytest.MonkeyPatch,
    console: MagicMock,
) -> None:
    config = SystemConfig(
        llm_provider=LLMProviderSettings(api_key=SecretStr("provider-secret")),
        auth=AuthSettings(),
    )
    execute = AsyncMock(return_value=GetSystemConfigUseCaseResponse(config=config))
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.system_config").GetSystemConfigUseCase, "execute", execute
    )
    monkeypatch.setattr(db_server_config, "_create_uow", MagicMock())
    close = AsyncMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection").DatabaseManager, "close", close
    )

    assert db_server_config.ShowDatabaseServerConfigCommand().handle(Namespace(database_url="postgresql+asyncpg://db"))

    output = console.print_plain.call_args.args[0]
    assert "provider-secret" not in output
    assert '"api_key"' not in output
    assert '"keys"' not in output
    close.assert_awaited_once()


def test_create_uow_builds_sessions_from_database_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = MagicMock()
    session = MagicMock()
    async_session = MagicMock(return_value=session)
    monkeypatch.setattr("sqlalchemy.ext.asyncio.AsyncSession", async_session)

    uow = db_server_config._create_uow(manager)
    created_session = uow._session_factory()  # pyright: ignore[reportPrivateUsage]  # Contract of the CLI UoW factory.

    assert created_session is session
    async_session.assert_called_once_with(manager.engine)


def test_show_reports_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    error = db_server_config.AppException(db_server_config.ValidationErrorCode.FIELD_INVALID, "load failed")
    monkeypatch.setattr(db_server_config, "_load_config", AsyncMock(side_effect=error))
    print_error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", print_error)

    assert not db_server_config.ShowDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db")
    )
    print_error.assert_called_once_with(error, title="Database Server Config Show Failed")


@pytest.mark.asyncio
async def test_update_config_executes_usecase_and_closes_database(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = MagicMock()
    manager.close = AsyncMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=manager),
    )
    uow = MagicMock()
    monkeypatch.setattr(db_server_config, "_create_uow", MagicMock(return_value=uow))
    execute = AsyncMock()
    usecase = MagicMock()
    usecase.execute = execute
    usecase_type = MagicMock(return_value=usecase)
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.system_config"), "UpdateSystemConfigUseCase", usecase_type
    )
    payload = db_server_config._config_to_update_input(SystemConfig())

    await db_server_config._update_config("postgresql+asyncpg://db", payload)

    usecase_type.assert_called_once_with(uow)
    assert execute.await_args is not None
    assert execute.await_args.args[0].payload is payload
    manager.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_config_closes_database_after_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = MagicMock()
    manager.close = AsyncMock()
    monkeypatch.setattr(
        importlib.import_module("filomesa.infrastructure.database.connection"),
        "DatabaseManager",
        MagicMock(return_value=manager),
    )
    monkeypatch.setattr(db_server_config, "_create_uow", MagicMock())
    usecase = MagicMock()
    usecase.execute = AsyncMock(side_effect=RuntimeError("update failed"))
    monkeypatch.setattr(
        importlib.import_module("filomesa.usecase.system_config"),
        "UpdateSystemConfigUseCase",
        MagicMock(return_value=usecase),
    )

    with pytest.raises(RuntimeError, match="update failed"):
        await db_server_config._update_config(
            "postgresql+asyncpg://db",
            db_server_config._config_to_update_input(SystemConfig()),
        )

    manager.close.assert_awaited_once()


def test_set_rejects_server_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """server.host and server.port are environment-owned and must be rejected."""
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)
    error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", error)

    for key in ("server.port", "server.host", "server"):
        command = db_server_config.SetDatabaseServerConfigCommand()
        args = Namespace(database_url="postgresql+asyncpg://db", key=key, value="9000")
        assert not command.handle(args)
        update.assert_not_awaited()
        assert "FILOMESA_API" in str(error.call_args)


def test_set_validates_complete_config_before_update(
    monkeypatch: pytest.MonkeyPatch,
    console: MagicMock,
) -> None:
    monkeypatch.setattr(
        db_server_config,
        "_load_config",
        AsyncMock(return_value=db_server_config._config_to_update_input(SystemConfig())),
    )
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)

    command = db_server_config.SetDatabaseServerConfigCommand()
    args = Namespace(database_url="postgresql+asyncpg://db", key="logging.level", value='"WARNING"')

    assert command.handle(args)
    assert update.await_args is not None
    assert update.await_args.args[1].logging.level == "WARNING"
    console.print_success.assert_called_once()


def test_set_rejects_unknown_key_without_writing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        db_server_config,
        "_load_config",
        AsyncMock(return_value=db_server_config._config_to_update_input(SystemConfig())),
    )
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)
    error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", error)

    assert not db_server_config.SetDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", key="database.url", value='"secret"')
    )
    update.assert_not_awaited()
    assert "secret" not in str(error.call_args)


def test_set_rejects_invalid_value_without_writing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        db_server_config,
        "_load_config",
        AsyncMock(return_value=db_server_config._config_to_update_input(SystemConfig())),
    )
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)
    error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", error)

    assert not db_server_config.SetDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", key="logging.level", value='{"not": "a-string"}')
    )
    update.assert_not_awaited()


def test_import_validates_payload_and_preserves_omitted_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = db_server_config._config_to_update_input(SystemConfig()).model_dump(mode="json", exclude_none=True)
    payload["logging"] = {"level": "WARNING", "format": "json"}
    input_path = tmp_path / "config.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)

    assert db_server_config.ImportDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", input=str(input_path))
    )
    assert update.await_args is not None
    request = update.await_args.args[1]
    assert request.logging.level == "WARNING"
    assert request.auth.access_session_expire_seconds == SystemConfig().auth.access_session_expire_seconds
    assert request.llm_provider.api_key is None


@pytest.mark.parametrize(
    ("input_name", "content"),
    [
        ("missing.json", None),
        ("invalid.json", "{invalid"),
    ],
)
def test_import_reports_unreadable_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    input_name: str,
    content: str | None,
) -> None:
    input_path = tmp_path / input_name
    if content is not None:
        input_path.write_text(content, encoding="utf-8")
    print_error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", print_error)

    assert not db_server_config.ImportDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", input=str(input_path))
    )
    assert "Unable to read" in print_error.call_args.args[0].message


def test_import_reports_invalid_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    input_path = tmp_path / "config.json"
    input_path.write_text('{"logging": {"level": 12345}}', encoding="utf-8")
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)
    print_error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", print_error)

    assert not db_server_config.ImportDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", input=str(input_path))
    )
    update.assert_not_awaited()
    assert "Invalid system configuration payload" in print_error.call_args.args[0].message


def test_import_reports_database_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = db_server_config._config_to_update_input(SystemConfig()).model_dump(mode="json", exclude_none=True)
    input_path = tmp_path / "config.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    error = db_server_config.AppException(db_server_config.ValidationErrorCode.FIELD_INVALID, "update failed")
    monkeypatch.setattr(db_server_config, "_update_config", AsyncMock(side_effect=error))
    print_error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", print_error)

    assert not db_server_config.ImportDatabaseServerConfigCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", input=str(input_path))
    )
    print_error.assert_called_once_with(error, title="Database Server Config Import Failed")


def test_parser_registers_database_recovery_commands() -> None:
    from filomesa.presentation.cli.main import CLI

    args = CLI().create_parser().parse_args(["db", "server-config", "show"])

    assert args.command == "db"
    assert args.db_command == "server-config"
    assert args.server_config_command == "show"
    assert args.requires_database is True


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://example.test", "https://example.test"),
        ("HTTPS://EXAMPLE.TEST:443", "https://example.test"),
        ("https://example.test:8443", "https://example.test:8443"),
        ("https://[2001:db8::1]:8443", "https://[2001:db8::1]:8443"),
    ],
)
def test_https_origin_canonicalizes_origin(value: str, expected: str) -> None:
    assert HttpsOrigin(value=value).value == expected


@pytest.mark.parametrize(
    "value",
    [
        "http://example.test",
        "https://example.test/path",
        "https://example.test?query=1",
        "https://example.test?",
        "https://example.test#fragment",
        "https://example.test#",
        "https://user@example.test",
        "https://*.example.test",
        "*",
        "https:///missing-host",
        "https://bad host.test",
        "https://bad..host.test",
        "https://example.test:99999",
    ],
)
def test_https_origin_rejects_non_origin_urls(value: str) -> None:
    with pytest.raises(ValidationError):
        HttpsOrigin(value=value)


def test_add_origin_appends_without_replacing_existing_origins(
    monkeypatch: pytest.MonkeyPatch,
    console: MagicMock,
) -> None:
    current = SystemConfig(cors=CorsSettings(origins=["https://existing.test"]))
    monkeypatch.setattr(
        db_server_config, "_load_config", AsyncMock(return_value=db_server_config._config_to_update_input(current))
    )
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)

    assert db_server_config.AddDatabaseServerConfigOriginCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", origin="https://public.test")
    )

    assert update.await_args is not None
    saved = update.await_args.args[1]
    assert saved.cors.origins == ["https://existing.test", "https://public.test"]
    console.print_success.assert_called_once()


def test_add_origin_is_idempotent(monkeypatch: pytest.MonkeyPatch, console: MagicMock) -> None:
    current = SystemConfig(cors=CorsSettings(origins=["https://public.test"]))
    monkeypatch.setattr(
        db_server_config, "_load_config", AsyncMock(return_value=db_server_config._config_to_update_input(current))
    )
    update = AsyncMock()
    monkeypatch.setattr(db_server_config, "_update_config", update)

    assert db_server_config.AddDatabaseServerConfigOriginCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", origin="https://PUBLIC.TEST:443")
    )

    update.assert_not_awaited()
    console.print_success.assert_called_once()


def test_add_origin_rejects_invalid_input_without_database_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load = AsyncMock()
    monkeypatch.setattr(db_server_config, "_load_config", load)
    error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", error)

    assert not db_server_config.AddDatabaseServerConfigOriginCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", origin="https://public.test/path")
    )

    load.assert_not_awaited()
    assert "Invalid HTTPS origin" in error.call_args.args[0].message


def test_add_origin_reports_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    error = db_server_config.AppException(db_server_config.ValidationErrorCode.FIELD_INVALID, "load failed")
    monkeypatch.setattr(db_server_config, "_load_config", AsyncMock(side_effect=error))
    print_error = MagicMock()
    monkeypatch.setattr(db_server_config, "print_cli_error", print_error)

    assert not db_server_config.AddDatabaseServerConfigOriginCommand().handle(
        Namespace(database_url="postgresql+asyncpg://db", origin="https://public.test")
    )

    print_error.assert_called_once_with(error, title="Database Server Config Add Origin Failed")


def test_parser_registers_add_origin_command() -> None:
    from filomesa.presentation.cli.main import CLI

    args = CLI().create_parser().parse_args(["db", "server-config", "add-origin", "https://example.test"])

    assert args.command == "db"
    assert args.db_command == "server-config"
    assert args.server_config_command == "add-origin"
    assert args.origin == "https://example.test"
    assert args.requires_database is True
