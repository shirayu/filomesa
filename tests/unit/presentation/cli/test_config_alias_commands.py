from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import config_alias as config_alias_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.config import GetAliasCommand, ListAliasCommand, SetAliasCommand, UnsetAliasCommand
from filomesa.presentation.cli.settings import CLISettings, FileCLISettingsStore

_MODELS = {"openai/gpt-4.1-mini"}


def _stub_fetch_models(_: CLIAuthState) -> set[str]:
    return _MODELS


def test_alias_set_persists_model_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    console = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "rich_console", console)
    monkeypatch.setattr(config_alias_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_alias_cli, "fetch_available_models", _stub_fetch_models)

    assert SetAliasCommand().handle(Namespace(alias="mini", model="openai/gpt-4.1-mini")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.model_aliases == {"mini": "openai/gpt-4.1-mini"}


def test_alias_set_rejects_unknown_model(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=Path("/nonexistent/cli-settings.json"))
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "print_cli_error", print_cli_error)
    monkeypatch.setattr(config_alias_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_alias_cli, "fetch_available_models", _stub_fetch_models)

    assert SetAliasCommand().handle(Namespace(alias="mini", model="openai/gpt-4.1")) is False
    print_cli_error.assert_called_once()


def test_alias_get_prints_model_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(CLISettings.model_validate({"model_aliases": {"mini": "openai/gpt-4.1-mini"}}))
    console = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "rich_console", console)

    assert GetAliasCommand().handle(Namespace(alias="mini")) is True
    console.print_plain.assert_called_once_with("openai/gpt-4.1-mini")


def test_alias_list_prints_aliases(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(
        CLISettings.model_validate(
            {"model_aliases": {"mini": "openai/gpt-4.1-mini", "sonnet": "anthropic/claude-3-7-sonnet"}}
        )
    )
    console = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "rich_console", console)

    assert ListAliasCommand().handle(Namespace()) is True
    console.print_header.assert_called_once()
    assert console.print_table_row.call_count == 2


def test_alias_unset_removes_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(CLISettings.model_validate({"model_aliases": {"mini": "openai/gpt-4.1-mini"}}))
    console = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "rich_console", console)

    assert UnsetAliasCommand().handle(Namespace(alias="mini")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.model_aliases == {}


def test_alias_set_reports_invalid_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=Path("/nonexistent/cli-settings.json"))
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "print_cli_error", print_cli_error)
    monkeypatch.setattr(config_alias_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_alias_cli, "fetch_available_models", _stub_fetch_models)

    assert SetAliasCommand().handle(Namespace(alias="openai/gpt-4.1", model="openai/gpt-4.1-mini")) is False
    print_cli_error.assert_called_once()


def test_alias_get_reports_unknown_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=Path("/nonexistent/cli-settings.json"))
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "print_cli_error", print_cli_error)

    assert GetAliasCommand().handle(Namespace(alias="missing")) is False
    print_cli_error.assert_called_once()


def test_alias_list_prints_info_when_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=Path("/nonexistent/cli-settings.json"))
    console = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "rich_console", console)

    assert ListAliasCommand().handle(Namespace()) is True
    console.print_info.assert_called_once_with("No CLI-local model aliases found.")


def test_alias_list_reports_store_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = MagicMock()
    settings_store.load.side_effect = AppException(AuthErrorCode.TOKEN_MISSING, "broken")
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "print_cli_error", print_cli_error)

    assert ListAliasCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_alias_unset_reports_unknown_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    settings_store = FileCLISettingsStore(settings_path=Path("/nonexistent/cli-settings.json"))
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_alias_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_alias_cli, "print_cli_error", print_cli_error)

    assert UnsetAliasCommand().handle(Namespace(alias="missing")) is False
    print_cli_error.assert_called_once()
