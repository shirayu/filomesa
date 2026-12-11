from argparse import Namespace
from datetime import UTC, datetime

import pytest

from filomesa.presentation.cli import auth_api_key as auth_api_key_cli
from filomesa.presentation.cli.auth_api_key import ApiKeyCommands, DeactivateApiKeyCommand, ListApiKeyCommand
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.schemas.responses.api_key import (
    ApiKeyDeactivateResponse,
    ApiKeyListResponse,
)


class StubClient:
    def __init__(
        self,
        response: ApiKeyListResponse | ApiKeyDeactivateResponse,
    ) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> ApiKeyListResponse | ApiKeyDeactivateResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


def test_auth_api_key_cli_does_not_expose_create_command() -> None:
    assert "create" not in ApiKeyCommands.commands


def _return_stub_client(current_auth_state: CLIAuthState, client: StubClient) -> StubClient:
    del current_auth_state
    return client


def test_auth_api_key_list_calls_api(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    command = ListApiKeyCommand()
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubClient(
        ApiKeyListResponse.model_validate(
            {
                "api_keys": [
                    {
                        "id": "11111111-1111-1111-1111-111111111111",
                        "name": "cli",
                        "scope": "user",
                        "is_active": True,
                        "last_used_at": None,
                        "expires_at": None,
                        "created_at": now,
                        "created_by": "22222222-2222-2222-2222-222222222222",
                        "created_by_username": "admin",
                    }
                ]
            }
        )
    )

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubClient:
        return _return_stub_client(current_auth_state, client)

    monkeypatch.setattr(auth_api_key_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(auth_api_key_cli, "create_api_client", _create_api_client)

    assert command.handle(Namespace(offset=1, limit=5, all=False)) is True
    assert client.calls == [("GET", "/auth/keys?offset=1&limit=5", {"response_model": ApiKeyListResponse})]


def test_auth_api_key_deactivate_calls_api(monkeypatch: pytest.MonkeyPatch) -> None:
    command = DeactivateApiKeyCommand()
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubClient(
        ApiKeyDeactivateResponse.model_validate(
            {
                "message": "API key deactivated successfully",
                "deactivated_key_id": "11111111-1111-1111-1111-111111111111",
            }
        )
    )

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubClient:
        return _return_stub_client(current_auth_state, client)

    monkeypatch.setattr(auth_api_key_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(auth_api_key_cli, "create_api_client", _create_api_client)

    assert command.handle(Namespace(api_key_id="11111111-1111-1111-1111-111111111111")) is True
    assert client.calls == [
        (
            "DELETE",
            "/auth/keys/11111111-1111-1111-1111-111111111111",
            {"response_model": ApiKeyDeactivateResponse},
        )
    ]
