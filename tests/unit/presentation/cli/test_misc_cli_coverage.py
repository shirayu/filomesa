import argparse
from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identity import build_model_annotation_key, build_model_match_key
from filomesa.presentation.cli import chat as chat_cli
from filomesa.presentation.cli import config as config_cli
from filomesa.presentation.cli import models as models_cli
from filomesa.presentation.cli.auth_state import (
    CLIAuthKind,
    CLIAuthState,
    FileCLIAuthStore,
    validate_auth_state_consistency,
)
from filomesa.presentation.cli.base import BaseLeafCommand
from filomesa.presentation.cli.chat import ReplCommand
from filomesa.presentation.cli.config import SetServerCommand
from filomesa.presentation.cli.models import ListModelsCommand
from filomesa.presentation.schemas.responses.model_catalog import ListModelsResponse


class StubModelsClient:
    def __init__(self, response: ListModelsResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> ListModelsResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


def _build_runtime_and_state(args: Namespace) -> tuple[object, chat_cli.ConversationState]:
    del args
    return object(), chat_cli.ConversationState(session_id=None, messages=[])


def _return_models_client(current_auth_state: CLIAuthState, client: StubModelsClient) -> StubModelsClient:
    del current_auth_state
    return client


def _fail_fdopen(fd: int, mode: str):
    del fd, mode
    raise RuntimeError("fdopen failed")


def _raise_close(fd: int) -> None:
    del fd
    raise OSError("already closed")


def test_base_leaf_command_default_methods() -> None:
    command = BaseLeafCommand()
    parser = argparse.ArgumentParser()

    assert command.add_arguments(parser) is None
    assert command.handle(Namespace()) is False


def test_repl_handle_returns_true_when_prompt_reader_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ReplCommand, "_create_runtime_and_state", staticmethod(_build_runtime_and_state))
    monkeypatch.setattr(ReplCommand, "_read_prompt", staticmethod(lambda: None))

    assert ReplCommand().handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=None)) is True


def test_list_models_reports_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    print_cli_error = MagicMock()

    def _raise_missing_auth() -> CLIAuthState:
        raise AppException(AuthErrorCode.TOKEN_MISSING, message="missing")

    monkeypatch.setattr(
        models_cli,
        "require_authenticated_auth_state",
        _raise_missing_auth,
    )
    monkeypatch.setattr(models_cli, "print_cli_error", print_cli_error)

    assert ListModelsCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_list_models_prints_empty_state(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubModelsClient(
        ListModelsResponse.model_validate({"models": [], "partial_errors": [], "availability": "no-models"})
    )
    console = MagicMock()

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubModelsClient:
        return _return_models_client(current_auth_state, client)

    monkeypatch.setattr(models_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(models_cli, "create_api_client", _create_api_client)
    monkeypatch.setattr(models_cli, "rich_console", console)

    assert ListModelsCommand().handle(Namespace()) is True
    console.print_info.assert_called_once_with("No models available.")


def test_list_models_with_no_partial_errors_skips_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    client = StubModelsClient(
        ListModelsResponse.model_validate(
            {
                "availability": "available",
                "models": [
                    {
                        "id": "openai/gpt-4.1",
                        "created": 0,
                        "object": "model",
                        "owned_by": "openai",
                        "provider": "openai",
                        "canonical_model_key": build_model_annotation_key("openai/gpt-4.1"),
                        "model_match_key": build_model_match_key("openai/gpt-4.1"),
                    }
                ],
                "partial_errors": [],
            }
        )
    )
    console = MagicMock()

    def _require_authenticated_auth_state() -> CLIAuthState:
        return auth_state

    def _create_api_client(current_auth_state: CLIAuthState) -> StubModelsClient:
        return _return_models_client(current_auth_state, client)

    monkeypatch.setattr(models_cli, "require_authenticated_auth_state", _require_authenticated_auth_state)
    monkeypatch.setattr(models_cli, "create_api_client", _create_api_client)
    monkeypatch.setattr(models_cli, "rich_console", console)

    assert ListModelsCommand().handle(Namespace()) is True
    console.print_warning.assert_not_called()


def test_set_server_without_existing_auth_skips_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_store = MagicMock()
    auth_store.load.return_value = None
    settings_store = MagicMock()
    settings_store.load.return_value = None
    console = MagicMock()

    monkeypatch.setattr(config_cli, "create_auth_store", lambda: auth_store)
    monkeypatch.setattr(config_cli, "create_settings_store", lambda: settings_store)
    monkeypatch.setattr(config_cli, "rich_console", console)

    assert SetServerCommand().handle(Namespace(server="http://127.0.0.1:8000")) is True
    console.print_warning.assert_not_called()


def test_auth_state_consistency_rejects_missing_api_key_for_api_key_kind() -> None:
    state = CLIAuthState.model_construct(
        server_url="http://127.0.0.1:8000",
        credential_type=CLIAuthKind.API_KEY,
        api_key=None,
    )

    with pytest.raises(AppException) as exc_info:
        validate_auth_state_consistency(state)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_file_cli_auth_store_load_returns_none_when_file_is_missing(tmp_path: Path) -> None:
    store = FileCLIAuthStore(auth_path=tmp_path / "missing.json")
    assert store.load() is None


def test_file_cli_auth_store_save_ignores_close_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    store = FileCLIAuthStore(auth_path=Path("unused-cli-auth.json"))
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})

    monkeypatch.setattr("filomesa.presentation.cli.auth_state.os.open", MagicMock(return_value=123))
    monkeypatch.setattr("filomesa.presentation.cli.auth_state.os.fdopen", _fail_fdopen)
    monkeypatch.setattr("filomesa.presentation.cli.auth_state.os.close", _raise_close)

    with pytest.raises(RuntimeError, match="fdopen failed"):
        store.save(state)
