from argparse import Namespace
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import auth as auth_cli
from filomesa.presentation.cli import auth_api_key as auth_api_key_cli
from filomesa.presentation.cli.auth import LoginCommand, LogoutCommand
from filomesa.presentation.cli.auth_api_key import DeactivateApiKeyCommand, ListApiKeyCommand
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.schemas.responses.api_key import ApiKeyListResponse
from filomesa.presentation.schemas.responses.auth import UserResponse


class StubClient:
    def __init__(self, response: UserResponse | ApiKeyListResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> UserResponse | ApiKeyListResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


def _return_stub_client(
    current_auth_state: CLIAuthState,
    client: StubClient,
    *,
    authenticated: bool = False,
) -> StubClient:
    del current_auth_state, authenticated
    return client


def _return_auth_tuple(args: Namespace, state: CLIAuthState, user: UserResponse) -> tuple[CLIAuthState, UserResponse]:
    del args
    return state, user


def _discard_saved_state(saved_state: CLIAuthState) -> None:
    del saved_state


def test_auth_login_requires_nonempty_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILOMESA_CLI_API_KEY", raising=False)

    def _empty_input(_prompt: str) -> str:
        return ""

    monkeypatch.setattr(auth_cli, "getpass", _empty_input)
    with pytest.raises(AppException) as exc_info:
        LoginCommand()._authenticate(Namespace(server="http://127.0.0.1:8000"))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED


@pytest.mark.parametrize("input_error", [EOFError, KeyboardInterrupt])
def test_auth_api_key_prompt_cancellation_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    input_error: type[BaseException],
) -> None:
    monkeypatch.delenv("FILOMESA_CLI_API_KEY", raising=False)

    def _cancel_input(_prompt: str) -> str:
        raise input_error

    monkeypatch.setattr(auth_cli, "getpass", _cancel_input)

    with pytest.raises(AppException) as exc_info:
        auth_cli._read_api_key()

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.message == "API key input cancelled."


def test_auth_login_requires_configured_server_when_server_is_omitted(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()

    monkeypatch.setattr(
        auth_cli,
        "require_server_auth_state",
        MagicMock(
            side_effect=AppException(
                ValidationErrorCode.FIELD_REQUIRED,
                message="Server URL is not configured.",
            )
        ),
    )

    def _api_key_input(_prompt: str) -> str:
        return "lp_test_key"

    monkeypatch.setattr(auth_cli, "getpass", _api_key_input)

    with pytest.raises(AppException) as exc_info:
        command._authenticate(Namespace(server=None))

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED


def test_auth_login_handle_raises_for_missing_credential_type(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000"})
    user = UserResponse.model_validate(
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "username": "admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
        }
    )

    def _authenticate(args: Namespace) -> tuple[CLIAuthState, UserResponse]:
        return _return_auth_tuple(args, state, user)

    monkeypatch.setattr(command, "_authenticate", _authenticate)
    monkeypatch.setattr(auth_cli, "save_auth_state", _discard_saved_state)

    with pytest.raises(AppException) as exc_info:
        command.handle(Namespace(server="http://127.0.0.1:8000"))

    assert exc_info.value.error_code == AuthErrorCode.TOKEN_MISSING


def test_auth_login_handle_reports_authentication_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()
    print_cli_error = MagicMock()

    def _raise_authenticate_error(args: Namespace) -> tuple[CLIAuthState, UserResponse]:
        del args
        raise AppException(ValidationErrorCode.FIELD_INVALID, "boom")

    monkeypatch.setattr(command, "_authenticate", _raise_authenticate_error)
    monkeypatch.setattr(auth_cli, "print_cli_error", print_cli_error)

    assert command.handle(Namespace(server="http://127.0.0.1:8000")) is False
    print_cli_error.assert_called_once()


def test_auth_logout_handles_missing_auth_state(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    store = MagicMock()
    store.load.return_value = None

    monkeypatch.setattr(auth_cli, "create_auth_store", lambda: store)
    monkeypatch.setattr(auth_cli, "rich_console", console)

    assert LogoutCommand().handle(Namespace()) is True
    console.print_info.assert_called_once_with("No saved CLI auth state found.")


def test_auth_logout_clears_auth_state_without_server(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    store = MagicMock()
    store.load.return_value = CLIAuthState.model_validate({"api_key": "lp_test_key"})

    monkeypatch.setattr(auth_cli, "create_auth_store", lambda: store)
    monkeypatch.setattr(auth_cli, "rich_console", console)

    assert LogoutCommand().handle(Namespace()) is True
    store.clear.assert_called_once()


def test_auth_logout_reports_store_load_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    print_cli_error = MagicMock()
    store = MagicMock()
    store.load.side_effect = AppException(ValidationErrorCode.FIELD_INVALID, "broken")

    monkeypatch.setattr(auth_cli, "create_auth_store", lambda: store)
    monkeypatch.setattr(auth_cli, "print_cli_error", print_cli_error)

    assert LogoutCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_auth_api_key_list_supports_admin_all_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    command = ListApiKeyCommand()
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubClient(ApiKeyListResponse.model_validate({"api_keys": []}))

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubClient:
        return _return_stub_client(current_auth_state, client)

    monkeypatch.setattr(auth_api_key_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(auth_api_key_cli, "create_api_client", _create_api_client)

    assert command.handle(Namespace(offset=0, limit=10, all=True)) is True
    assert client.calls == [("GET", "/api/admin/keys?offset=0&limit=10", {"response_model": ApiKeyListResponse})]


def test_auth_api_key_commands_report_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    print_cli_error = MagicMock()
    monkeypatch.setattr(
        auth_api_key_cli,
        "require_authenticated_auth_state",
        lambda: (_ for _ in ()).throw(AppException(ValidationErrorCode.FIELD_INVALID, "boom")),
    )
    monkeypatch.setattr(auth_api_key_cli, "print_cli_error", print_cli_error)

    assert ListApiKeyCommand().handle(Namespace(offset=0, limit=10, all=False)) is False
    assert DeactivateApiKeyCommand().handle(Namespace(api_key_id="11111111-1111-1111-1111-111111111111")) is False
    assert print_cli_error.call_count == 2
