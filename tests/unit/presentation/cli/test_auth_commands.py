from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import auth as auth_cli
from filomesa.presentation.cli.auth import LoginCommand, LogoutCommand, WhoAmICommand
from filomesa.presentation.cli.auth_state import CLIAuthKind, CLIAuthState, FileCLIAuthStore
from filomesa.presentation.schemas.responses.auth import UserResponse


class StubClient:
    def __init__(self, response: UserResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> UserResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


def _return_stub_client(current_auth_state: CLIAuthState, client: StubClient) -> StubClient:
    del current_auth_state
    return client


def test_auth_whoami_requires_login(monkeypatch: pytest.MonkeyPatch) -> None:
    print_cli_error = MagicMock()
    monkeypatch.setattr(
        auth_cli,
        "require_authenticated_auth_state",
        MagicMock(side_effect=AppException(AuthErrorCode.TOKEN_MISSING, message="Not logged in")),
    )
    monkeypatch.setattr(auth_cli, "print_cli_error", print_cli_error)

    assert WhoAmICommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_auth_whoami_prints_user(monkeypatch: pytest.MonkeyPatch) -> None:
    command = WhoAmICommand()
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubClient(
        UserResponse.model_validate(
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "username": "admin",
                "email": "admin@example.com",
                "role": "admin",
                "is_active": True,
            }
        )
    )
    console = MagicMock()

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubClient:
        return _return_stub_client(current_auth_state, client)

    monkeypatch.setattr(auth_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(auth_cli, "create_api_client", _create_api_client)
    monkeypatch.setattr(auth_cli, "rich_console", console)

    assert command.handle(Namespace()) is True
    assert client.calls == [("GET", "/api/users/me", {"response_model": UserResponse})]


def test_auth_login_supports_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()
    client = StubClient(
        UserResponse.model_validate(
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "username": "admin",
                "email": "admin@example.com",
                "role": "admin",
                "is_active": True,
            }
        )
    )
    saved: dict[str, CLIAuthState] = {}

    def _create_api_client(auth_state: CLIAuthState, authenticated: bool = True) -> StubClient:
        assert authenticated is True
        assert auth_state.credential_type == CLIAuthKind.API_KEY
        assert auth_state.api_key == "lp_test_key"
        return client

    def _save_auth_state(auth_state: CLIAuthState) -> None:
        saved["auth_state"] = auth_state

    monkeypatch.setattr(auth_cli, "create_api_client", _create_api_client)
    monkeypatch.setattr(auth_cli, "save_auth_state", _save_auth_state)
    monkeypatch.setenv("FILOMESA_CLI_API_KEY", "lp_test_key")
    console = MagicMock()
    monkeypatch.setattr(auth_cli, "rich_console", console)

    assert command.handle(Namespace(server="http://example.test:8000"))
    assert saved["auth_state"].credential_type == CLIAuthKind.API_KEY
    console.print_warning.assert_called_once()


def test_auth_login_prompts_without_echo_when_environment_key_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()
    monkeypatch.delenv("FILOMESA_CLI_API_KEY", raising=False)
    prompt = MagicMock(return_value="lp_prompted_key")
    monkeypatch.setattr(auth_cli, "getpass", prompt)
    client = StubClient(
        UserResponse.model_validate(
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "username": "admin",
                "email": "admin@example.com",
                "role": "admin",
                "is_active": True,
            }
        )
    )

    def _create_api_client(_state: CLIAuthState) -> StubClient:
        return client

    monkeypatch.setattr(auth_cli, "create_api_client", _create_api_client)
    monkeypatch.setattr(auth_cli, "save_auth_state", MagicMock())

    monkeypatch.setattr(
        auth_cli,
        "require_server_auth_state",
        lambda: CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000"}),
    )

    assert command.handle(Namespace(server=None))
    prompt.assert_called_once_with("API key: ")


def test_auth_login_echo_free_prompt_failure_aborts(monkeypatch: pytest.MonkeyPatch) -> None:
    command = LoginCommand()
    monkeypatch.delenv("FILOMESA_CLI_API_KEY", raising=False)
    monkeypatch.setattr(auth_cli, "getpass", MagicMock(side_effect=auth_cli.GetPassWarning("no tty")))
    print_cli_error = MagicMock()
    monkeypatch.setattr(auth_cli, "print_cli_error", print_cli_error)

    assert command.handle(Namespace(server="https://example.test")) is False
    print_cli_error.assert_called_once()


@pytest.mark.parametrize(
    ("server_url", "should_warn"),
    [
        ("http://localhost:8000", False),
        ("http://127.0.0.1:8000", False),
        ("http://[::1]:8000", False),
        ("http://example.test:8000", True),
        ("https://example.test:8000", False),
    ],
)
def test_insecure_http_server_classification(server_url: str, should_warn: bool) -> None:
    assert auth_cli._is_insecure_remote_http(server_url) is should_warn


def test_auth_logout_clears_token_but_preserves_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = FileCLIAuthStore(auth_path=tmp_path / "cli_auth.json")
    store.save(CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"}))
    console = MagicMock()

    monkeypatch.setattr(auth_cli, "create_auth_store", lambda: store)
    monkeypatch.setattr(auth_cli, "rich_console", console)

    assert LogoutCommand().handle(Namespace()) is True
    saved = store.load()
    assert saved is not None
    assert saved.api_key is None
    assert saved.credential_type is None
