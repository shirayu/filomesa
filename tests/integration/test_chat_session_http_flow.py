"""Chat session create -> replace -> list -> delete through the real app, authorization, and database."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from contextlib import ExitStack, contextmanager

import httpx2
import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.value_objects.durable_runtime_contract import RUNTIME_CONTRACT_VERSION_HEADER
from tests.integration.test_login_settings_composition import _create_login_user
from tests.integration.test_refresh_cookie_flow import _compose_settings_env, _composed_client, _csrf_header

_BASE_URL = "http://testserver"
# Wire value of the runtime contract version the frontend sends; pinned here so a version bump is a deliberate edit.
_RUNTIME_CONTRACT_VERSION = "1"
_OWNER_TITLE = "owner session title"
_OTHER_TITLE = "other session title"
_CREATED_TEXT = "owner text written at creation"
_REPLACED_TEXT = "owner text written by replacement"
_OTHER_TEXT = "other user text"


def _text_message(text: str) -> dict[str, object]:
    return {"role": "user", "parts": [{"type": "text", "text": text}]}


def _login(client: httpx2.Client, credentials: tuple[str, str]) -> None:
    assert client.get("/auth/csrf").status_code == 200
    username, password = credentials
    response = client.post("/auth/login", data={"username": username, "password": password})
    assert response.status_code == 200, response.text


def _create_session(client: httpx2.Client, *, title: str, text: str) -> dict[str, object]:
    response = client.post(
        "/api/sessions",
        json={"session_title": title, "messages": [_text_message(text)]},
        headers=_csrf_header(client),
    )
    assert response.status_code == 200, response.text
    return response.json()["session"]


def _exported_texts(client: httpx2.Client, session_id: object) -> list[str]:
    """Read persisted message text through a separate request, independent of the mutation response."""
    response = client.get(f"/api/sessions/{session_id}/export")
    assert response.status_code == 200, response.text
    return [part["text"] for message in response.json()["messages"] for part in message["parts"]]


def _assert_session_not_found(response: httpx2.Response) -> None:
    assert response.status_code == 404, response.text
    assert response.json()["error_code"] == ChatErrorCode.SESSION_NOT_FOUND


@contextmanager
def _two_logged_in_clients(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[httpx2.Client, httpx2.Client]]:
    owner = asyncio.run(_create_login_user(isolated_database_url))
    other = asyncio.run(_create_login_user(isolated_database_url))
    _compose_settings_env(monkeypatch, runtime_url=isolated_runtime_database_url, cookie_secure=False)
    with ExitStack() as stack:
        owner_client = stack.enter_context(_composed_client(_BASE_URL))
        other_client = stack.enter_context(_composed_client(_BASE_URL))
        for client in (owner_client, other_client):
            client.headers[RUNTIME_CONTRACT_VERSION_HEADER] = _RUNTIME_CONTRACT_VERSION
        _login(owner_client, owner)
        _login(other_client, other)
        yield owner_client, other_client


def test_chat_session_lifecycle_and_cross_user_isolation(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A PUT save appends to the persisted history, lists stay per owner, and other users are locked out."""
    with _two_logged_in_clients(isolated_database_url, isolated_runtime_database_url, monkeypatch) as (owner, other):
        created = _create_session(owner, title=_OWNER_TITLE, text=_CREATED_TEXT)
        other_session = _create_session(other, title=_OTHER_TITLE, text=_OTHER_TEXT)
        session_id = created["id"]
        assert _exported_texts(owner, session_id) == [_CREATED_TEXT]

        replaced = owner.put(
            f"/api/sessions/{session_id}",
            json={"expected_revision": created["revision"], "messages": [_text_message(_REPLACED_TEXT)]},
            headers=_csrf_header(owner),
        )
        assert replaced.status_code == 200, replaced.text
        latest_revision = replaced.json()["session"]["revision"]
        assert latest_revision != created["revision"]
        assert _exported_texts(owner, session_id) == [_CREATED_TEXT, _REPLACED_TEXT]

        owner_list = owner.get("/api/sessions")
        assert owner_list.status_code == 200, owner_list.text
        assert owner_list.json()["total_count"] == 1
        assert [(s["id"], s["title"]) for s in owner_list.json()["sessions"]] == [(session_id, _OWNER_TITLE)]
        other_list = other.get("/api/sessions")
        assert other_list.json()["total_count"] == 1
        assert [(s["id"], s["title"]) for s in other_list.json()["sessions"]] == [(other_session["id"], _OTHER_TITLE)]

        # Another user holding the correct latest revision still must not see or delete the session.
        _assert_session_not_found(other.get(f"/api/sessions/{session_id}/export"))
        _assert_session_not_found(
            other.delete(
                f"/api/sessions/{session_id}",
                params={"expected_revision": latest_revision},
                headers=_csrf_header(other),
            )
        )
        assert _exported_texts(owner, session_id) == [_CREATED_TEXT, _REPLACED_TEXT]

        deleted = owner.delete(
            f"/api/sessions/{session_id}",
            params={"expected_revision": latest_revision},
            headers=_csrf_header(owner),
        )
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["success"] is True
        _assert_session_not_found(owner.get(f"/api/sessions/{session_id}/export"))
        assert owner.get("/api/sessions").json()["total_count"] == 0
        assert other.get("/api/sessions").json()["total_count"] == 1
