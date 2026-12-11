from argparse import Namespace
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli import chat as chat_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.chat import ListSessionsCommand, ShowSessionCommand
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.responses.chat import ChatSessionListResponse
from tests.unit.presentation.cli.session_repl_test_support import StubChatClient


def test_sessions_list_applies_offset(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = ListSessionsCommand()
    now = datetime.now(UTC)
    page0 = ChatSessionListResponse.model_validate(
        {
            "sessions": [
                {
                    "id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "title": "one",
                    "created_at": now,
                    "last_activity": now,
                    "revision": 1,
                },
                {
                    "id": "22222222-2222-2222-2222-222222222222",
                    "user_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "title": "two",
                    "created_at": now,
                    "last_activity": now,
                    "revision": 1,
                },
            ],
            "page": 0,
            "limit": 2,
            "has_more": True,
            "next_page": 1,
            "total_count": 3,
        }
    )
    page1 = ChatSessionListResponse.model_validate(
        {
            "sessions": [
                {
                    "id": "33333333-3333-3333-3333-333333333333",
                    "user_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "title": "three",
                    "created_at": now,
                    "last_activity": now,
                    "revision": 1,
                }
            ],
            "page": 1,
            "limit": 2,
            "has_more": False,
            "next_page": None,
            "total_count": 3,
        }
    )
    client = StubChatClient(
        responses={"GET /api/sessions?page=0&limit=2": [page0], "GET /api/sessions?page=1&limit=2": [page1]}
    )
    console = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(limit=2, offset=1))

    assert result is True
    printed_ids = [call.args[0] for call in console.print_table_row.call_args_list]
    assert printed_ids == ["22222222-2222-2222-2222-222222222222", "33333333-3333-3333-3333-333333333333"]


def test_sessions_show_prints_history(
    monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState, resumed_history: ChatPortableDocument
) -> None:
    command = ShowSessionCommand()
    client = StubChatClient(
        responses={
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=0&limit=1000&order=asc": [
                resumed_history
            ]
        }
    )
    console = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(session_id="11111111-1111-1111-1111-111111111111"))

    assert result is True
    assert console.print_table_row.call_count == 2


def test_sessions_show_prints_branching_history(
    monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState
) -> None:
    """Viewing a session should not reject branched histories."""
    command = ShowSessionCommand()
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
                    "parts": [{"type": "text", "text": "left"}],
                    "text_content": "left",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "33333333-3333-3333-3333-333333333333",
                    "created_at": now,
                },
                {
                    "id": "55555555-5555-5555-5555-555555555555",
                    "role": "assistant",
                    "parts": [{"type": "text", "text": "right"}],
                    "text_content": "right",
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
    console = MagicMock()

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(session_id="11111111-1111-1111-1111-111111111111"))

    assert result is True
    assert console.print_table_row.call_count == 3


def test_sessions_list_prints_empty_state(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    """Empty session lists should print a friendly message."""
    command = ListSessionsCommand()
    client = StubChatClient(
        responses={
            "GET /api/sessions?page=0&limit=20": [
                ChatSessionListResponse.model_validate(
                    {
                        "sessions": [],
                        "page": 0,
                        "limit": 20,
                        "has_more": False,
                        "next_page": None,
                        "total_count": 0,
                    }
                )
            ]
        }
    )
    console = MagicMock()

    def _create_chat_api_client(auth_state: CLIAuthState) -> StubChatClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(chat_cli, "require_authenticated_auth_state", lambda: authenticated_profile)
    monkeypatch.setattr(chat_cli, "create_api_client", _create_chat_api_client)
    monkeypatch.setattr(chat_cli, "rich_console", console)

    result = command.handle(Namespace(limit=20, offset=0))

    assert result is True
    console.print_info.assert_called_once_with("No saved sessions found.")


def test_sessions_list_returns_false_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Session list failures should be reported via CLI error helper."""
    command = ListSessionsCommand()
    print_cli_error = MagicMock()

    monkeypatch.setattr(
        chat_cli,
        "require_authenticated_auth_state",
        lambda: (_ for _ in ()).throw(AppException(ValidationErrorCode.FIELD_INVALID, "boom")),
    )
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(limit=20, offset=0))

    assert result is False
    print_cli_error.assert_called_once()


def test_sessions_show_returns_false_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Session show failures should be reported via CLI error helper."""
    command = ShowSessionCommand()
    print_cli_error = MagicMock()

    monkeypatch.setattr(
        chat_cli,
        "require_authenticated_auth_state",
        lambda: (_ for _ in ()).throw(AppException(ValidationErrorCode.FIELD_INVALID, "boom")),
    )
    monkeypatch.setattr(chat_cli, "print_cli_error", print_cli_error)

    result = command.handle(Namespace(session_id="11111111-1111-1111-1111-111111111111"))

    assert result is False
    print_cli_error.assert_called_once()
