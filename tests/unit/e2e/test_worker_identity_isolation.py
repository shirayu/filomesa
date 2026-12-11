"""Mutation-sensitive proof that account and resource mutations are worker-scoped.

Two xdist workers must never resolve the same identity for either account-scoped
mutation (worker_test_user_credentials) or global/named-resource mutation
(e2e_openai_provider), and each identity must be stable across repeated calls
for the same worker so cleanup and reuse stay deterministic.
"""

from __future__ import annotations

from typing import TypeGuard

import pytest

from tests.e2e import auth_helpers
from tests.e2e.auth_helpers import create_or_reuse_worker_user, make_e2e_worker_username
from tests.e2e.openai_mock_provider import make_e2e_provider_id


def _is_string_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)  # pyright: ignore[reportUnknownVariableType] - stub JSON mapping keys are untyped


class _StubResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        self.ok = status_code < 400
        self.text = f"status={status_code}"

    def raise_for_status(self) -> None:
        if not self.ok:
            raise AssertionError(self.text)


class _StubSession:
    def __init__(self, login_status: int = 200, create_status: int = 201) -> None:
        self._login_status = login_status
        self._create_status = create_status
        self.cookies: dict[str, str] = {"filomesa_csrf_token": "csrf-token"}
        self.headers: dict[str, str] = {}
        self.created_usernames: list[str] = []

    def post(self, url: str, **kwargs: object) -> _StubResponse:
        if url.endswith("/auth/login"):
            return _StubResponse(self._login_status)
        if url.endswith("/api/admin/users"):
            json_body = kwargs.get("json")
            assert _is_string_object_dict(json_body)
            username = json_body.get("username")
            assert isinstance(username, str)
            self.created_usernames.append(username)
            return _StubResponse(self._create_status)
        raise AssertionError(f"unexpected POST {url}")


def test_account_mutation_is_worker_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two workers must create/reuse two distinct accounts, never the same one."""
    sessions: list[_StubSession] = []

    def fake_session_factory() -> _StubSession:
        session = _StubSession()
        sessions.append(session)
        return session

    monkeypatch.setattr(auth_helpers.requests, "Session", fake_session_factory)

    admin_credentials = {"username": "admin", "password": "admin-password"}
    first = create_or_reuse_worker_user(
        frontend_url="http://frontend",
        admin_credentials=admin_credentials,
        worker_id="gw0",
    )
    second = create_or_reuse_worker_user(
        frontend_url="http://frontend",
        admin_credentials=admin_credentials,
        worker_id="gw1",
    )

    assert first["username"] != second["username"]
    assert first["username"] == make_e2e_worker_username("gw0")
    assert second["username"] == make_e2e_worker_username("gw1")
    assert [username for session in sessions for username in session.created_usernames] == [
        first["username"],
        second["username"],
    ]


def test_account_mutation_failure_is_not_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed user creation must fail fixture setup instead of returning credentials."""
    monkeypatch.setattr(auth_helpers.requests, "Session", lambda: _StubSession(create_status=500))

    with pytest.raises(AssertionError, match="status=500"):
        create_or_reuse_worker_user(
            frontend_url="http://frontend",
            admin_credentials={"username": "admin", "password": "admin-password"},
            worker_id="gw-failure",
        )


def test_account_mutation_reuses_the_same_worker_identity_on_repeat_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same worker must resolve to the same account across repeated fixture setup."""
    monkeypatch.setattr(auth_helpers.requests, "Session", lambda: _StubSession(create_status=400))

    admin_credentials = {"username": "admin", "password": "admin-password"}
    first_call = create_or_reuse_worker_user(
        frontend_url="http://frontend",
        admin_credentials=admin_credentials,
        worker_id="gw3",
    )
    second_call = create_or_reuse_worker_user(
        frontend_url="http://frontend",
        admin_credentials=admin_credentials,
        worker_id="gw3",
    )

    assert first_call == second_call


@pytest.mark.parametrize("worker_ids", [("gw0", "gw1"), ("gw2", "gw10"), ("master", "gw0")])
def test_resource_mutation_is_worker_scoped(worker_ids: tuple[str, str]) -> None:
    """Two workers must resolve two distinct global provider resource identities."""
    first_worker, second_worker = worker_ids

    first_provider_id = make_e2e_provider_id(first_worker)
    second_provider_id = make_e2e_provider_id(second_worker)

    assert first_provider_id != second_provider_id


def test_resource_mutation_identity_is_stable_for_the_same_worker() -> None:
    """The same worker must resolve to the same resource identity across repeated calls."""
    assert make_e2e_provider_id("gw5") == make_e2e_provider_id("gw5")
