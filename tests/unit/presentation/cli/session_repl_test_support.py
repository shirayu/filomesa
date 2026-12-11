from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.responses.chat import SaveChatSessionResponse


class StubChatClient:
    def __init__(
        self, *, sse_events: list[str] | None = None, responses: dict[str, list[object]] | None = None
    ) -> None:
        self.sse_events = sse_events or []
        self.responses = responses or {}
        self.sse_calls: list[tuple[str, str, dict[str, object]]] = []
        self.model_calls: list[tuple[str, str, dict[str, object]]] = []

    def request_sse(self, method: str, path: str, **kwargs: object) -> Iterator[str]:
        self.sse_calls.append((method, path, dict(kwargs)))
        return iter(self.sse_events)

    def request_model(self, method: str, path: str, **kwargs: object) -> object:
        self.model_calls.append((method, path, dict(kwargs)))
        key = f"{method} {path}"
        queue = self.responses.get(key)
        if not queue:
            raise AssertionError(f"Unexpected request: {key}")
        return queue.pop(0)


@pytest.fixture
def authenticated_profile() -> CLIAuthState:
    return CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})


@pytest.fixture
def resumed_history() -> ChatPortableDocument:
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
                "revision": 1,
            },
            "messages": [
                {
                    "id": "33333333-3333-3333-3333-333333333333",
                    "role": "user",
                    "parts": [{"type": "text", "text": "hello"}],
                    "text_content": "hello",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": None,
                    "created_at": now,
                },
                {
                    "id": "44444444-4444-4444-4444-444444444444",
                    "role": "assistant",
                    "parts": [{"type": "text", "text": "hi"}],
                    "text_content": "hi",
                    "session_id": "11111111-1111-1111-1111-111111111111",
                    "user_id": "22222222-2222-2222-2222-222222222222",
                    "parent_chat_message_id": "33333333-3333-3333-3333-333333333333",
                    "created_at": now,
                },
            ],
            "total_count": 2,
            "workflow_execution_history": {
                "entries": [],
                "next_cursor": None,
            },
        }
    )


def build_save_response(*, content: str) -> SaveChatSessionResponse:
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
                },
            ],
        }
    )
