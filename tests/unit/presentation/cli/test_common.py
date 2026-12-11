from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import common
from filomesa.presentation.cli.api_client import HTTPCLIAPIClient
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.common import (
    SERVER_URL_REQUIRED_MESSAGE,
    create_api_client,
    create_auth_store,
    create_settings_store,
    load_auth_state,
    load_cli_settings,
    print_cli_error,
    require_authenticated_auth_state,
    require_server_auth_state,
    save_auth_state,
    save_cli_settings,
    validate_auth_state_payload,
    validate_settings_payload,
)
from filomesa.presentation.cli.settings import CLISettings


class StubAuthStore:
    def __init__(self, state: CLIAuthState | None = None) -> None:
        self.state = state
        self.saved_state: CLIAuthState | None = None
        self.auth_path = Path("/nonexistent/cli_auth.json")

    def load(self) -> CLIAuthState | None:
        return self.state

    def save(self, state: CLIAuthState) -> None:
        self.saved_state = state

    def clear(self) -> None:
        self.state = None


class StubSettingsStore:
    def __init__(self, settings: CLISettings | None = None) -> None:
        self.settings = settings
        self.saved_settings: CLISettings | None = None
        self.settings_path = Path("/nonexistent/cli_settings.json")

    def load(self) -> CLISettings | None:
        return self.settings

    def save(self, settings: CLISettings) -> None:
        self.saved_settings = settings

    def clear(self) -> None:
        self.settings = None


def test_create_auth_store_returns_file_store() -> None:
    assert create_auth_store().__class__.__name__ == "FileCLIAuthStore"


def test_create_settings_store_returns_file_store() -> None:
    assert create_settings_store().__class__.__name__ == "FileCLISettingsStore"


def test_load_auth_state_uses_default_store(monkeypatch: pytest.MonkeyPatch) -> None:
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    store = StubAuthStore(state)

    monkeypatch.setattr(common, "create_auth_store", lambda: store)

    assert load_auth_state() == state


def test_save_auth_state_uses_default_store(monkeypatch: pytest.MonkeyPatch) -> None:
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    store = StubAuthStore()

    monkeypatch.setattr(common, "create_auth_store", lambda: store)

    save_auth_state(state)

    assert store.saved_state == state


def test_load_cli_settings_uses_default_store(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = CLISettings.model_validate({"output_format": "json"})
    store = StubSettingsStore(settings)

    monkeypatch.setattr(common, "create_settings_store", lambda: store)

    assert load_cli_settings() == settings


def test_save_cli_settings_uses_default_store(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = CLISettings.model_validate({"output_format": "json"})
    store = StubSettingsStore()

    monkeypatch.setattr(common, "create_settings_store", lambda: store)

    save_cli_settings(settings)

    assert store.saved_settings == settings


def test_create_api_client_requires_server_url() -> None:
    state = CLIAuthState.model_validate({"api_key": "lp_test_key"})

    with pytest.raises(AppException) as exc_info:
        create_api_client(state)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED
    assert exc_info.value.message == SERVER_URL_REQUIRED_MESSAGE


def test_create_api_client_disables_auth_when_requested() -> None:
    state = CLIAuthState.from_payload(
        {
            "server_url": "http://127.0.0.1:8000",
            "credential_type": "api_key",
            "api_key": "lp_test_key",
        }
    )

    client = create_api_client(state, authenticated=False)

    assert isinstance(client, HTTPCLIAPIClient)
    config = client._config
    assert config.credential_type is None
    assert config.api_key is None


def test_require_server_auth_state_rejects_missing_state() -> None:
    with pytest.raises(AppException) as exc_info:
        require_server_auth_state(StubAuthStore(None))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED


def test_require_authenticated_auth_state_rejects_missing_auth() -> None:
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000"})

    with pytest.raises(AppException) as exc_info:
        require_authenticated_auth_state(StubAuthStore(state))

    assert exc_info.value.error_code == AuthErrorCode.TOKEN_MISSING


def test_require_authenticated_auth_state_returns_state_when_auth_exists() -> None:
    state = CLIAuthState.from_payload({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})

    assert require_authenticated_auth_state(StubAuthStore(state)) == state


def test_print_cli_error_falls_back_to_error_code(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(common, "rich_console", console)

    print_cli_error(AppException(AuthErrorCode.TOKEN_MISSING), title="Auth Failed")

    console.print_error.assert_called_once_with(AuthErrorCode.TOKEN_MISSING.value, title="Auth Failed")


def test_print_cli_error_renders_upgrade_required_with_expected_version(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(common, "rich_console", console)
    error = AppException(
        ServerErrorCode.RUNTIME_CONTRACT_VERSION_MISMATCH,
        message="Runtime contract version mismatch.",
        context={"upgrade_required": True, "expected_version": 1},
    )

    print_cli_error(error, title="Ask Failed")

    rendered_message = console.print_error.call_args.args[0]
    assert "(expected: 1)" in rendered_message
    assert "Upgrade" in rendered_message


def test_validate_auth_state_payload_rejects_invalid_payload() -> None:
    with pytest.raises(AppException) as exc_info:
        validate_auth_state_payload({"server_url": "not-a-url"})

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_validate_settings_payload_rejects_invalid_payload() -> None:
    with pytest.raises(AppException) as exc_info:
        validate_settings_payload({"output_format": "xml"})

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
