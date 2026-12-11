import json
from argparse import Namespace
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from filomesa.presentation.cli import chat as chat_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.chat import AskCommand
from filomesa.presentation.cli.settings import CLISettings
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.responses.chat import SaveChatSessionResponse
from tests.factories import validate_json_array, validate_json_object
from tests.unit.presentation.cli.session_repl_test_support import StubChatClient


def _build_save_response(*, content: str = "Hello world") -> SaveChatSessionResponse:
    now = datetime.now(UTC)
    return SaveChatSessionResponse.model_validate(
        {
            "session": {
                "id": "11111111-1111-1111-1111-111111111111",
                "user_id": "22222222-2222-2222-2222-222222222222",
                "title": "hello",
                "created_at": now,
                "last_activity": now,
                "revision": 2,
            },
            "saved_message_count": 2,
            "saved_messages": [
                {
                    "id": "55555555-5555-5555-5555-555555555555",
                    "role": "user",
                    "parts": [{"type": "text", "text": "hello"}],
                    "text_content": "hello",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "44444444-4444-4444-4444-444444444444",
                    "created_at": now,
                },
                {
                    "id": "66666666-6666-6666-6666-666666666666",
                    "role": "assistant",
                    "parts": [{"type": "text", "text": content}],
                    "text_content": content,
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "55555555-5555-5555-5555-555555555555",
                    "created_at": now,
                    "generation_request": {"model": "openai/gpt-4.1"},
                    "generation_result": {"token_usage": {"total_tokens": 12}},
                },
            ],
        }
    )


def test_ask_streams_and_saves_session(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = AskCommand()
    client = StubChatClient(
        sse_events=[
            json.dumps(
                {
                    "id": "chatcmpl-1",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": "openai/gpt-4.1",
                    "choices": [{"index": 0, "delta": {"content": "Hello "}, "finish_reason": None}],
                }
            ),
            json.dumps(
                {
                    "id": "chatcmpl-1",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": "openai/gpt-4.1",
                    "choices": [{"index": 0, "delta": {"content": "world"}, "finish_reason": "stop"}],
                }
            ),
            '{"type":"metadata","generation_request":{"model":"openai/gpt-4.1"},"generation_result":{"token_usage":{"total_tokens":12}},"generation_telemetry":{}}',
            "[DONE]",
        ],
        responses={"POST /api/sessions": [_build_save_response()]},
    )
    console = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(prompt="hello", model="openai/gpt-4.1", temp=False, session_id=None))

    assert result is True
    assert client.sse_calls[0][0:2] == ("POST", "/api/chat/completions")
    save_call = client.model_calls[0]
    save_kwargs = validate_json_object(save_call[2])
    save_body = validate_json_object(save_kwargs["json_body"])
    messages = validate_json_array(save_body["messages"])
    assert save_call[0:2] == ("POST", "/api/sessions")
    assert messages[0]["parts"][0]["type"] == "text"
    assert messages[0]["parts"][0]["text"] == "hello"
    assert "parent_chat_message_id" not in messages[0]
    assert messages[1]["parts"][0]["type"] == "text"
    assert messages[1]["parts"][0]["text"] == "Hello world"
    assert (
        validate_json_object(validate_json_object(messages[1]["generation_result"])["token_usage"])["total_tokens"]
        == 12
    )
    console.print_info.assert_called_once()


def test_ask_with_temp_skips_save(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = AskCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"Scratch"},"finish_reason":"stop"}]}',
            "[DONE]",
        ]
    )
    console = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(prompt="scratch", model="openai/gpt-4.1", temp=True, session_id=None))

    assert result is True
    assert client.model_calls == []
    console.print_info.assert_not_called()


def test_ask_resolves_model_alias(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = AskCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1-mini","choices":[{"index":0,"delta":{"content":"Hello"},"finish_reason":"stop"}]}',
            "[DONE]",
        ],
        responses={"POST /api/sessions": [_build_save_response(content="Hello")]},
    )

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)
    monkeypatch.setattr(
        chat_cli,
        "create_settings_store",
        lambda: MagicMock(load=lambda: CLISettings.model_validate({"model_aliases": {"mini": "openai/gpt-4.1-mini"}})),
    )

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)

    result = command.handle(Namespace(prompt="hello", model="mini", temp=False, session_id=None))

    assert result is True
    request_body = validate_json_object(validate_json_object(client.sse_calls[0][2])["json_body"])
    assert request_body["model"] == "openai/gpt-4.1-mini"


def test_ask_uses_default_model_when_flag_omitted(
    monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState
) -> None:
    command = AskCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1-mini","choices":[{"index":0,"delta":{"content":"Hello"},"finish_reason":"stop"}]}',
            "[DONE]",
        ],
        responses={"POST /api/sessions": [_build_save_response(content="Hello")]},
    )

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

    result = command.handle(Namespace(prompt="hello", model=None, temp=False, session_id=None))

    assert result is True
    request_body = validate_json_object(validate_json_object(client.sse_calls[0][2])["json_body"])
    assert request_body["model"] == "openai/gpt-4.1-mini"


def test_ask_fails_without_model_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    command = AskCommand()
    print_cli_error = MagicMock()

    monkeypatch.setattr(chat_cli, "create_settings_store", lambda: MagicMock(load=lambda: CLISettings()))
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(prompt="hello", model=None, temp=False, session_id=None))

    assert result is False
    print_cli_error.assert_called_once()


def test_ask_resumes_existing_linear_session(
    monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState, resumed_history: ChatPortableDocument
) -> None:
    command = AskCommand()
    client = StubChatClient(
        sse_events=[
            '{"id":"chatcmpl-1","object":"chat.completion.chunk","created":0,"model":"openai/gpt-4.1","choices":[{"index":0,"delta":{"content":"continued"},"finish_reason":"stop"}]}',
            "[DONE]",
        ],
        responses={
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=0&limit=1000&order=asc": [
                resumed_history
            ],
            "PUT /api/sessions/11111111-1111-1111-1111-111111111111": [_build_save_response(content="continued")],
        },
    )

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)

    result = command.handle(
        Namespace(
            prompt="hello",
            model="openai/gpt-4.1",
            temp=False,
            session_id="11111111-1111-1111-1111-111111111111",
        )
    )

    assert result is True
    sse_body = validate_json_object(validate_json_object(client.sse_calls[0][2])["json_body"])
    sse_messages = validate_json_array(sse_body["messages"])
    assert sse_messages == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
        {"role": "user", "content": "hello"},
    ]
    save_body = validate_json_object(validate_json_object(client.model_calls[1][2])["json_body"])
    save_messages = validate_json_array(save_body["messages"])
    assert client.model_calls[1][0] == "PUT"
    assert client.model_calls[1][1] == "/api/sessions/11111111-1111-1111-1111-111111111111"
    assert "session_id" not in save_body
    assert save_body["expected_revision"] == 1
    assert save_messages[0]["parent_chat_message_id"] == "44444444-4444-4444-4444-444444444444"
    assert save_messages[1]["parent_chat_message_id"] == save_messages[0]["id"]


def test_ask_rejects_branched_session(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = AskCommand()
    now = datetime.now(UTC)
    branched_history = ChatPortableDocument.model_validate(
        {
            "export_info": {"format_version": "2.0", "exported_at": now},
            "session": {
                "id": "11111111-1111-1111-1111-111111111111",
                "user_id": "22222222-2222-2222-2222-222222222222",
                "title": "branched",
                "created_at": now,
                "last_activity": now,
                "revision": 1,
            },
            "messages": [
                {
                    "id": "33333333-3333-3333-3333-333333333333",
                    "role": "user",
                    "parts": [{"type": "text", "text": "root"}],
                    "text_content": "root",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": None,
                    "created_at": now,
                },
                {
                    "id": "44444444-4444-4444-4444-444444444444",
                    "role": "assistant",
                    "parts": [{"type": "text", "text": "a"}],
                    "text_content": "a",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "33333333-3333-3333-3333-333333333333",
                    "created_at": now,
                },
                {
                    "id": "55555555-5555-5555-5555-555555555555",
                    "role": "assistant",
                    "parts": [{"type": "text", "text": "b"}],
                    "text_content": "b",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "33333333-3333-3333-3333-333333333333",
                    "created_at": now,
                },
            ],
            "total_count": 3,
            "workflow_execution_history": {
                "entries": [],
                "next_cursor": None,
            },
        }
    )
    client = StubChatClient(
        responses={
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=0&limit=1000&order=asc": [
                branched_history
            ]
        }
    )
    print_cli_error = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(
        Namespace(
            prompt="hello",
            model="openai/gpt-4.1",
            temp=False,
            session_id="11111111-1111-1111-1111-111111111111",
        )
    )

    assert result is False
    assert client.sse_calls == []
    print_cli_error.assert_called_once()
