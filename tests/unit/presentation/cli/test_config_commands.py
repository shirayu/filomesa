import argparse
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import config as config_cli
from filomesa.presentation.cli.auth_state import CLIAuthState, FileCLIAuthStore
from filomesa.presentation.cli.config import (
    ClearAuthCommand,
    GetConfigCommand,
    SetConfigCommand,
    SetServerCommand,
    ShowConfigCommand,
    UnsetConfigCommand,
)
from filomesa.presentation.cli.settings import CLIConfigKey, CLISettings, FileCLISettingsStore

_STUB_MODELS = {"openai/gpt-4.1-mini"}


def _stub_fetch_models(_: CLIAuthState) -> set[str]:
    return _STUB_MODELS


def test_config_set_parser_lists_supported_keys(capsys: pytest.CaptureFixture[str]) -> None:
    parser = argparse.ArgumentParser()

    SetConfigCommand().add_arguments(parser)

    with pytest.raises(SystemExit):
        parser.parse_args(["--help"])

    help_text = capsys.readouterr().out
    for key in CLIConfigKey:
        assert key.value in help_text


def test_config_set_parser_rejects_unknown_key() -> None:
    parser = argparse.ArgumentParser()

    SetConfigCommand().add_arguments(parser)

    with pytest.raises(SystemExit):
        parser.parse_args(["unknown", "value"])


def test_config_show_prints_saved_state(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.auth_path = Path("/nonexistent/cli_auth.json")
    auth_store.load.return_value = CLIAuthState.model_validate(
        {"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"}
    )
    settings_store = MagicMock()
    settings_store.settings_path = Path("/nonexistent/cli_settings.json")
    settings_store.load.return_value = CLISettings.model_validate({"output_format": "json"})
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert ShowConfigCommand().handle(Namespace()) is True
    console.print_header.assert_called_once()


def test_config_show_reports_store_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.side_effect = AppException(AuthErrorCode.TOKEN_MISSING, "broken")
    settings_store = MagicMock()
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert ShowConfigCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_config_set_server_preserves_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    auth_store.save(CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"}))
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert SetServerCommand().handle(Namespace(server="http://127.0.0.1:9000")) is True
    saved = auth_store.load()
    assert saved is not None
    assert str(saved.server_url) == "http://127.0.0.1:9000/"
    assert saved.api_key == "lp_test_key"


def test_config_set_updates_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert SetConfigCommand().handle(Namespace(key="default_temp_mode", value="true")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.default_temp_mode is True


def test_config_set_updates_boolean_setting_to_false(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert SetConfigCommand().handle(Namespace(key="default_temp_mode", value="false")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.default_temp_mode is False


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("output_format", "json", "json"),
        ("default_session_behavior", "temp", "temp"),
    ],
)
def test_config_set_updates_string_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: str, expected: str
) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert SetConfigCommand().handle(Namespace(key=key, value=value)) is True
    settings = settings_store.load()
    assert settings is not None
    assert str(getattr(settings, key)) == expected


def test_config_set_reports_unknown_key(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings()
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert SetConfigCommand().handle(Namespace(key="unknown", value="value")) is False
    print_cli_error.assert_called_once()


def test_config_clear_auth_preserves_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    auth_store.save(CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"}))
    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)

    assert ClearAuthCommand().handle(Namespace()) is True
    saved = auth_store.load()
    assert saved is not None
    assert str(saved.server_url) == "http://127.0.0.1:8000/"
    assert saved.auth_value is None


def test_config_clear_auth_reports_store_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.side_effect = AppException(AuthErrorCode.TOKEN_MISSING, "broken")
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert ClearAuthCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_config_clear_auth_prints_info_when_nothing_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert ClearAuthCommand().handle(Namespace()) is True
    console.print_info.assert_called_once_with("No saved CLI auth state found.")


def test_config_clear_auth_clears_store_without_server(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = CLIAuthState.model_validate({"api_key": "lp_test_key"})
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert ClearAuthCommand().handle(Namespace()) is True
    auth_store.clear.assert_called_once()


def test_config_get_prints_value(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000"})
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings.model_validate({"default_session_behavior": "temp"})
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert GetConfigCommand().handle(Namespace(key="default_session_behavior")) is True
    console.print_plain.assert_called_once_with("temp")


def test_config_get_prints_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings.model_validate({"default_model": "mini"})
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert GetConfigCommand().handle(Namespace(key="default_model")) is True
    console.print_plain.assert_called_once_with("mini")


def test_config_get_reports_invalid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings()
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert GetConfigCommand().handle(Namespace(key="unknown")) is False
    print_cli_error.assert_called_once()


def test_config_set_reports_invalid_boolean(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings()
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert SetConfigCommand().handle(Namespace(key="default_temp_mode", value="maybe")) is False
    print_cli_error.assert_called_once()


def test_config_unset_resets_setting_to_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(CLISettings.model_validate({"output_format": "json", "default_temp_mode": True}))
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert UnsetConfigCommand().handle(Namespace(key="output_format")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.output_format.value == "text"


@pytest.mark.parametrize("key", ["default_temp_mode", "default_session_behavior"])
def test_config_unset_resets_other_settings_to_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(
        CLISettings.model_validate(
            {"output_format": "json", "default_temp_mode": True, "default_session_behavior": "temp"}
        )
    )
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert UnsetConfigCommand().handle(Namespace(key=key)) is True
    settings = settings_store.load()
    assert settings is not None
    if key == "default_temp_mode":
        assert settings.default_temp_mode is False
        assert settings.default_session_behavior.value == "temp"
    else:
        assert settings.default_temp_mode is True
        assert settings.default_session_behavior.value == "save"


def test_config_set_updates_default_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)
    monkeypatch.setattr(config_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_cli, "fetch_available_models", _stub_fetch_models)

    assert SetConfigCommand().handle(Namespace(key="default_model", value="openai/gpt-4.1-mini")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.default_model == "openai/gpt-4.1-mini"


def test_config_set_updates_default_model_from_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(CLISettings.model_validate({"model_aliases": {"mini": "openai/gpt-4.1-mini"}}))
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)
    monkeypatch.setattr(config_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_cli, "fetch_available_models", _stub_fetch_models)

    assert SetConfigCommand().handle(Namespace(key="default_model", value="mini")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.default_model == "mini"


def test_config_set_rejects_unknown_default_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)
    monkeypatch.setattr(config_cli, "require_authenticated_auth_state", lambda: MagicMock())
    monkeypatch.setattr(config_cli, "fetch_available_models", _stub_fetch_models)

    assert SetConfigCommand().handle(Namespace(key="default_model", value="openai/gpt-4.1")) is False
    print_cli_error.assert_called_once()


def test_config_unset_resets_default_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    settings_store.save(CLISettings.model_validate({"default_model": "mini"}))
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert UnsetConfigCommand().handle(Namespace(key="default_model")) is True
    settings = settings_store.load()
    assert settings is not None
    assert settings.default_model is None


def test_config_unset_clears_auth_store_when_server_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings()
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert UnsetConfigCommand().handle(Namespace(key="server_url")) is True
    auth_store.clear.assert_called_once()


def test_config_unset_preserves_auth_record_when_server_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth_store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    settings_store = FileCLISettingsStore(settings_path=tmp_path / "cli_settings.json")
    auth_store.save(CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000"}))
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert UnsetConfigCommand().handle(Namespace(key="server_url")) is True
    saved = auth_store.load()
    assert saved is not None
    assert saved.server_url is None


def test_config_unset_reports_unknown_key(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = CLISettings()
    print_cli_error = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "print_cli_error", print_cli_error)

    assert UnsetConfigCommand().handle(Namespace(key="unknown")) is False
    print_cli_error.assert_called_once()
