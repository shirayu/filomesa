from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.generation_record import GenerationResult
from filomesa.presentation.cli.chat_runtime import (
    ChatConversationRuntime,
    ConversationState,
    build_path_with_query,
    ensure_linear_history,
)
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.responses.chat import (
    ChatMessageResponse,
    ChatSessionListResponse,
    SaveChatSessionResponse,
)


class StubRuntimeClient:
    def __init__(self, responses: dict[str, list[object]]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> object:
        self.calls.append((method, path, dict(kwargs)))
        key = f"{method} {path}"
        queue = self.responses[key]
        return queue.pop(0)


def _message(
    *,
    message_id: str,
    role: str,
    content: str,
    parent_id: str | None,
) -> ChatMessageResponse:
    return ChatMessageResponse.model_validate(
        {
            "id": message_id,
            "role": role,
            "parts": [{"type": "text", "text": content}],
            "text_content": content,
            "session_id": "11111111-1111-1111-1111-111111111111",
            "user_id": "22222222-2222-2222-2222-222222222222",
            "parent_chat_message_id": parent_id,
            "created_at": datetime.now(UTC),
        }
    )


def _history(messages: list[dict[str, Any]]) -> ChatPortableDocument:
    now = datetime.now(UTC)
    return ChatPortableDocument.model_validate(
        {
            "export_info": {"format_version": "2.0", "exported_at": now},
            "session": {
                "id": "11111111-1111-1111-1111-111111111111",
                "user_id": "22222222-2222-2222-2222-222222222222",
                "title": "saved",
                "created_at": now,
                "last_activity": now,
                "revision": 3,
            },
            "messages": messages,
            "total_count": len(messages),
            "workflow_execution_history": {
                "entries": [],
                "next_cursor": None,
            },
        }
    )


def test_conversation_state_latest_message_id_returns_none_for_empty_state() -> None:
    """Empty state should have no latest message id."""
    assert ConversationState().latest_message_id is None


def test_load_state_skips_duplicate_messages_across_pages() -> None:
    """Repeated messages across pages should only be kept once."""
    client = StubRuntimeClient(
        responses={
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=0&limit=2&order=asc": [
                _history(
                    [
                        _message(
                            message_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                            role="user",
                            content="hello",
                            parent_id=None,
                        ).model_dump(mode="json"),
                        _message(
                            message_id="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                            role="assistant",
                            content="hi",
                            parent_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                        ).model_dump(mode="json"),
                    ]
                )
            ],
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=2&limit=2&order=asc": [
                _history(
                    [
                        _message(
                            message_id="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                            role="assistant",
                            content="hi",
                            parent_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                        ).model_dump(mode="json"),
                    ]
                )
            ],
        }
    )

    state = ChatConversationRuntime(client).load_state("11111111-1111-1111-1111-111111111111", page_size=2)

    assert len(state.messages) == 2
    assert state.session_id == UUID("11111111-1111-1111-1111-111111111111")
    assert state.session_revision == 3


def test_fetch_session_history_does_not_record_a_message_without_an_id() -> None:
    """Defensive pagination bookkeeping must not use a missing ID as a deduplication key."""
    session_id = UUID("11111111-1111-1111-1111-111111111111")
    response = SimpleNamespace(
        session=SimpleNamespace(id=session_id, revision=3),
        messages=[SimpleNamespace(id=None)],
    )
    client = StubRuntimeClient(
        responses={
            "GET /api/sessions/11111111-1111-1111-1111-111111111111/export?offset=0&limit=2&order=asc": [response]
        }
    )

    loaded_id, loaded_revision, messages = ChatConversationRuntime(client).fetch_session_history(
        str(session_id), page_size=2
    )

    assert loaded_id == session_id
    assert loaded_revision == 3
    assert len(messages) == 1
    assert messages[0].id is None


def test_save_turn_sends_expected_revision_for_existing_session() -> None:
    """Existing CLI session saves must use the loaded session revision."""
    now = datetime.now(UTC)
    session_id = UUID("11111111-1111-1111-1111-111111111111")
    client = StubRuntimeClient(
        responses={
            f"PUT /api/sessions/{session_id}": [
                SaveChatSessionResponse.model_validate(
                    {
                        "session": {
                            "id": str(session_id),
                            "user_id": "22222222-2222-2222-2222-222222222222",
                            "title": "saved",
                            "created_at": now,
                            "last_activity": now,
                            "revision": 8,
                        },
                        "saved_messages": [],
                        "saved_message_count": 0,
                    }
                )
            ]
        }
    )
    state = ConversationState(session_id=session_id, session_revision=7)

    result = ChatConversationRuntime(client).save_turn(
        state=state,
        prompt="hello",
        assistant_text="hi",
        assistant_metadata=None,
    )

    assert result.session_revision == 8
    request_body = client.calls[0][2]["json_body"]
    assert isinstance(request_body, dict)
    assert client.calls[0][0] == "PUT"
    assert client.calls[0][1] == f"/api/sessions/{session_id}"
    assert "session_id" not in request_body
    assert request_body["expected_revision"] == 7


def test_save_turn_uses_shared_session_save_route_for_new_session() -> None:
    """CLI new chat uses the same backend-observable save adapter as browser create."""
    now = datetime.now(UTC)
    session_id = UUID("11111111-1111-1111-1111-111111111111")
    client = StubRuntimeClient(
        responses={
            "POST /api/sessions": [
                SaveChatSessionResponse.model_validate(
                    {
                        "session": {
                            "id": str(session_id),
                            "user_id": "22222222-2222-2222-2222-222222222222",
                            "title": "saved",
                            "created_at": now,
                            "last_activity": now,
                            "revision": 1,
                        },
                        "saved_messages": [],
                        "saved_message_count": 0,
                    }
                )
            ]
        }
    )

    result = ChatConversationRuntime(client).save_turn(
        state=ConversationState(),
        prompt="hello",
        assistant_text="hi",
        assistant_metadata=None,
    )

    assert result.session_id == session_id
    assert client.calls[0][0:2] == ("POST", "/api/sessions")
    request_body = client.calls[0][2]["json_body"]
    assert isinstance(request_body, dict)
    assert "caller_kind" not in request_body


def test_save_turn_rejects_existing_session_without_loaded_revision() -> None:
    """CLI resume cannot update an existing session without canonical revision state."""
    session_id = UUID("11111111-1111-1111-1111-111111111111")
    state = ConversationState(session_id=session_id, session_revision=None)
    client = StubRuntimeClient(responses={})

    with pytest.raises(AppException) as exc_info:
        ChatConversationRuntime(client).save_turn(
            state=state,
            prompt="hello",
            assistant_text="hi",
            assistant_metadata=None,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED
    assert client.calls == []


def test_list_sessions_uses_sequential_page_when_next_page_is_missing() -> None:
    """Missing next_page should fall back to page + 1."""
    now = datetime.now(UTC)
    client = StubRuntimeClient(
        responses={
            "GET /api/sessions?page=0&limit=1": [
                ChatSessionListResponse.model_validate(
                    {
                        "sessions": [
                            {
                                "id": "11111111-1111-1111-1111-111111111111",
                                "user_id": "22222222-2222-2222-2222-222222222222",
                                "title": "one",
                                "created_at": now,
                                "last_activity": now,
                                "revision": 1,
                            }
                        ],
                        "page": 0,
                        "limit": 1,
                        "has_more": True,
                        "next_page": None,
                        "total_count": 2,
                    }
                )
            ],
            "GET /api/sessions?page=1&limit=1": [
                ChatSessionListResponse.model_validate(
                    {
                        "sessions": [
                            {
                                "id": "33333333-3333-3333-3333-333333333333",
                                "user_id": "22222222-2222-2222-2222-222222222222",
                                "title": "two",
                                "created_at": now,
                                "last_activity": now,
                                "revision": 1,
                            }
                        ],
                        "page": 1,
                        "limit": 1,
                        "has_more": False,
                        "next_page": None,
                        "total_count": 2,
                    }
                )
            ],
        }
    )

    sessions = ChatConversationRuntime(client).list_sessions(offset=0, limit=2, page_size=1)

    assert len(sessions) == 2
    assert client.calls[1][1] == "/api/sessions?page=1&limit=1"


def test_list_sessions_returns_empty_result_when_limit_is_zero() -> None:
    """Zero-limit queries should short-circuit without API calls."""
    client = StubRuntimeClient(responses={})

    assert ChatConversationRuntime(client).list_sessions(offset=0, limit=0) == []
    assert client.calls == []


def test_build_path_with_query_returns_path_without_query_string() -> None:
    """Empty query params should return the original path."""
    assert build_path_with_query("/api/sessions", {}) == "/api/sessions"


def test_ensure_linear_history_returns_empty_list_for_empty_input() -> None:
    """Empty histories should remain empty."""
    assert ensure_linear_history([]) == []


def test_chat_message_response_rejects_message_without_id() -> None:
    """ChatMessageResponse.id is required, so messages without ids fail validation before ensure_linear_history runs."""
    with pytest.raises(ValidationError):
        ChatMessageResponse.model_validate(
            {
                "id": None,
                "role": "user",
                "parts": [{"type": "text", "text": "hello"}],
                "text_content": "hello",
                "session_id": "11111111-1111-1111-1111-111111111111",
                "user_id": "22222222-2222-2222-2222-222222222222",
                "parent_chat_message_id": None,
                "created_at": datetime.now(UTC),
            }
        )


def test_load_state_rejects_messages_without_ids() -> None:
    """Session loading should reject persisted messages without ids at the ChatPortableDocument schema boundary."""
    with pytest.raises(ValidationError):
        _history(
            [
                {
                    "id": None,
                    "role": "user",
                    "parts": [{"type": "text", "text": "hello"}],
                    "text_content": "hello",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": None,
                    "created_at": datetime.now(UTC),
                }
            ]
        )


def test_ensure_linear_history_rejects_non_linear_roots() -> None:
    """Multiple roots should be rejected."""
    with pytest.raises(AppException) as exc_info:
        ensure_linear_history(
            [
                _message(message_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", role="user", content="a", parent_id=None),
                _message(message_id="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", role="user", content="b", parent_id=None),
            ]
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_ensure_linear_history_rejects_cycle() -> None:
    """Cycles should be rejected."""
    first = _message(message_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", role="user", content="a", parent_id=None)
    second = _message(
        message_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        role="assistant",
        content="b",
        parent_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    )

    with pytest.raises(AppException) as exc_info:
        ensure_linear_history([first, second])

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_ensure_linear_history_rejects_disconnected_messages() -> None:
    """Disconnected chains should be rejected."""
    with pytest.raises(AppException) as exc_info:
        ensure_linear_history(
            [
                _message(message_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", role="user", content="a", parent_id=None),
                _message(
                    message_id="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                    role="assistant",
                    content="b",
                    parent_id="cccccccc-cccc-cccc-cccc-cccccccccccc",
                ),
            ]
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_completion_messages_leave_out_only_interrupted_answers_without_output() -> None:
    def answer(message_id: str, content: str, result: dict[str, Any], parent_id: str) -> ChatMessageResponse:
        message = _message(message_id=message_id, role="assistant", content=content, parent_id=parent_id)
        return message.model_copy(update={"generation_result": GenerationResult.model_validate(result)})

    ids = [f"33333333-3333-3333-3333-{index:012d}" for index in range(5)]
    failed = {"failure": {"source": "server_observed"}}
    state = ConversationState(
        messages=[
            _message(message_id=ids[0], role="user", content="Q1", parent_id=None),
            answer(ids[1], "", failed, ids[0]),
            _message(message_id=ids[2], role="user", content="Q2", parent_id=ids[1]),
            answer(ids[3], "partial", failed, ids[2]),
            answer(ids[4], " ", {"finish_reason": "aborted"}, ids[3]),
        ]
    )

    assert state.completion_messages() == [
        {"role": "user", "content": "Q1"},
        {"role": "user", "content": "Q2"},
        {"role": "assistant", "content": "partial"},
    ]
