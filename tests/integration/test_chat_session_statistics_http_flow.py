"""Session statistics through the real app, authorization, and database."""

from __future__ import annotations

import uuid

import httpx2
import pytest

from tests.integration.test_chat_session_http_flow import (
    _assert_session_not_found,
    _two_logged_in_clients,
)
from tests.integration.test_refresh_cookie_flow import _csrf_header


def _answer(message_id: uuid.UUID, parent_id: uuid.UUID, total_tokens: int) -> dict[str, object]:
    return {
        "id": str(message_id),
        "parent_chat_message_id": str(parent_id),
        "role": "assistant",
        "parts": [{"type": "text", "text": "answer"}],
        "generation_result": {"finish_reason": "stop", "token_usage": {"total_tokens": total_tokens}},
        "generation_telemetry": {
            "started_at": "2026-12-24T00:00:00Z",
            "completed_at": "2026-12-24T00:00:01Z",
            "time_to_first_token_ms": 40,
        },
    }


def _statistics(client: httpx2.Client, session_id: object) -> dict[str, object]:
    response = client.get(f"/api/sessions/{session_id}/statistics")
    assert response.status_code == 200, response.text
    return response.json()


def test_statistics_cover_every_branch_and_follow_deletion(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    question_id, source_id, sibling_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    question = {"id": str(question_id), "role": "user", "parts": [{"type": "text", "text": "question"}]}
    with _two_logged_in_clients(isolated_database_url, isolated_runtime_database_url, monkeypatch) as (owner, other):
        created = owner.post(
            "/api/sessions",
            json={
                "session_title": "statistics",
                "messages": [question, _answer(source_id, question_id, 10), _answer(sibling_id, question_id, 4)],
            },
            headers=_csrf_header(owner),
        )
        assert created.status_code == 200, created.text
        session = created.json()["session"]
        session_id = session["id"]

        assert _statistics(owner, session_id) == {
            "generation_count": 2,
            "failed_count": 0,
            "aborted_count": 0,
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": 14,
            "missing_total_tokens_count": 0,
            "total_duration_ms": 2000,
            "average_time_to_first_token_ms": 40,
        }
        _assert_session_not_found(other.get(f"/api/sessions/{session_id}/statistics"))

        deleted = owner.delete(
            f"/api/sessions/{session_id}/messages/{source_id}",
            params={"expected_revision": session["revision"]},
            headers=_csrf_header(owner),
        )
        assert deleted.status_code == 200, deleted.text
        after = _statistics(owner, session_id)
        assert (after["generation_count"], after["total_tokens"]) == (1, 4)
