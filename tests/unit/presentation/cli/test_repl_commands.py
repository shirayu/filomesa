from argparse import Namespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import chat as chat_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.chat import ReplCommand
from filomesa.presentation.cli.chat_runtime import ConversationState
from filomesa.presentation.cli.settings import CLISettings
from tests.factories import validate_json_object
from tests.unit.presentation.cli.session_repl_test_support import StubChatClient, build_save_response


def test_repl_runs_single_turn(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = ReplCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":"stop"}]}',
            "[DONE]",
        ],
        responses={"POST /api/sessions": [build_save_response(content="hi")]},
    )
    console = MagicMock()
    console.get_input.side_effect = ["hello", "/exit"]

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=None))

    assert result is True
    assert len(client.sse_calls) == 1
    assert len(client.model_calls) == 1
    console.print_info.assert_called_with("REPL ended.")


def test_repl_rejects_temp_with_session_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """Temporary mode cannot resume persisted sessions."""
    command = ReplCommand()
    console = MagicMock()
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=True, session_id="session-1"))

    assert result is False
    console.print_error.assert_called_once()


def test_repl_returns_false_when_runtime_creation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runtime setup failures should be reported as CLI errors."""
    command = ReplCommand()
    print_cli_error = MagicMock()

    def _raise_runtime_error(args: Namespace) -> tuple[object, ConversationState]:
        del args
        raise AppException(ValidationErrorCode.FIELD_INVALID, "boom")

    monkeypatch.setattr(
        ReplCommand,
        "_create_runtime_and_state",
        staticmethod(_raise_runtime_error),
    )
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=None))

    assert result is False
    print_cli_error.assert_called_once()


def test_repl_uses_default_model_when_flag_omitted(
    monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState
) -> None:
    command = ReplCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1-mini","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":"stop"}]}',
            "[DONE]",
        ],
        responses={"POST /api/sessions": [build_save_response(content="hi")]},
    )
    console = MagicMock()
    console.get_input.side_effect = ["hello", "/exit"]

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)
    monkeypatch.setattr(
        chat_cli,
        "create_settings_store",
        lambda: MagicMock(load=lambda: CLISettings.model_validate({"default_model": "openai/gpt-4.1-mini"})),
    )

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(model=None, temp=False, session_id=None))

    assert result is True
    request_body = validate_json_object(validate_json_object(client.sse_calls[0][2])["json_body"])
    assert request_body["model"] == "openai/gpt-4.1-mini"


def test_repl_fails_without_model_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    command = ReplCommand()
    print_cli_error = MagicMock()

    monkeypatch.setattr(chat_cli, "create_settings_store", lambda: MagicMock(load=lambda: CLISettings()))
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(model=None, temp=False, session_id=None))

    assert result is False
    print_cli_error.assert_called_once()


def test_repl_prints_resumed_session_info(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resumed sessions should print the session identifier."""
    command = ReplCommand()
    console = MagicMock()

    state = ConversationState(session_id=UUID("11111111-1111-1111-1111-111111111111"), messages=[])

    def _create_runtime_and_state(args: Namespace) -> tuple[object, ConversationState]:
        del args
        return object(), state

    monkeypatch.setattr(ReplCommand, "_create_runtime_and_state", staticmethod(_create_runtime_and_state))
    monkeypatch.setattr(ReplCommand, "_read_prompt", staticmethod(lambda: "/exit"))
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=state.session_id))

    assert result is True
    console.print_info.assert_any_call(f"Resumed session: {state.session_id}")


def test_repl_continues_on_blank_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Blank prompts should be ignored and the loop should continue."""
    command = ReplCommand()
    console = MagicMock()
    prompts = iter(["", "/quit"])

    def _create_runtime_and_state(args: Namespace) -> tuple[object, ConversationState]:
        del args
        return object(), ConversationState(session_id=None, messages=[])

    monkeypatch.setattr(
        ReplCommand,
        "_create_runtime_and_state",
        staticmethod(_create_runtime_and_state),
    )
    monkeypatch.setattr(ReplCommand, "_read_prompt", staticmethod(lambda: next(prompts)))
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=None))

    assert result is True
    console.print_info.assert_called_with("REPL ended.")


def test_repl_returns_false_when_turn_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn failures should abort the REPL."""
    command = ReplCommand()
    print_cli_error = MagicMock()

    def _create_runtime_and_state(args: Namespace) -> tuple[object, ConversationState]:
        del args
        return object(), ConversationState(session_id=None, messages=[])

    def _raise_turn_error(
        *, runtime: object, state: ConversationState, model: str, prompt: str, temp: bool
    ) -> ConversationState:
        del runtime, state, model, prompt, temp
        raise AppException(ValidationErrorCode.FIELD_INVALID, "turn failed")

    monkeypatch.setattr(
        ReplCommand,
        "_create_runtime_and_state",
        staticmethod(_create_runtime_and_state),
    )
    monkeypatch.setattr(ReplCommand, "_read_prompt", staticmethod(lambda: "hello"))
    monkeypatch.setattr(ReplCommand, "_run_turn", staticmethod(_raise_turn_error))
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(model="openai/gpt-4.1", temp=False, session_id=None))

    assert result is False
    print_cli_error.assert_called_once()


def test_read_prompt_returns_none_on_interrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    """EOF and keyboard interrupts should close the REPL cleanly."""
    console = MagicMock()
    console.get_input.side_effect = KeyboardInterrupt()
    monkeypatch.setattr(chat_cli, "rich_console", console)

    assert ReplCommand._read_prompt() is None
    console.print_plain.assert_called_once_with("")
    console.print_info.assert_called_once_with("REPL ended.")


def test_run_turn_returns_existing_state_in_temp_mode() -> None:
    """Temporary turns should not persist chat history."""
    runtime = MagicMock()
    state = ConversationState(session_id=None, messages=[])
    runtime.stream_completion.return_value = ("hi", None)

    next_state = ReplCommand._run_turn(
        runtime=runtime,
        state=state,
        model="openai/gpt-4.1",
        prompt="hello",
        temp=True,
    )

    assert next_state is state
    runtime.save_turn.assert_not_called()
