"""Unit tests for E2E authentication state caching."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from playwright.sync_api import StorageState

from tests.e2e import auth_helpers


def _state() -> StorageState:
    return {"cookies": [], "origins": []}


def _page(*urls: str) -> MagicMock:
    page = MagicMock()
    page.url = ""
    page.context.storage_state.return_value = _state()
    remaining_urls = list(urls)

    def goto(_url: str) -> None:
        page.url = remaining_urls.pop(0) if remaining_urls else _url

    page.goto.side_effect = goto
    page.request.post.return_value.ok = True
    return page


def test_login_as_user_reauthenticates_when_cached_state_redirects_to_login() -> None:
    username = "cached-user"
    auth_helpers._AUTH_CACHE.clear()
    auth_helpers._AUTH_CACHE[username] = _state()
    page = _page("http://frontend/login", "http://frontend/chat")

    auth_helpers.login_as_user(
        page,
        "http://frontend",
        {"username": username, "password": "password"},
    )

    page.request.post.assert_called_once()
    assert page.url == "http://frontend/chat"
    assert username in auth_helpers._AUTH_CACHE


def test_login_fresh_as_user_invalidates_previous_cached_state() -> None:
    username = "fresh-user"
    auth_helpers._AUTH_CACHE.clear()
    auth_helpers._AUTH_CACHE[username] = _state()
    page = _page("http://frontend/chat")

    auth_helpers.login_fresh_as_user(
        page,
        "http://frontend",
        {"username": username, "password": "password"},
    )

    assert username not in auth_helpers._AUTH_CACHE


def test_login_retries_only_bounded_429_using_retry_after() -> None:
    auth_helpers._AUTH_CACHE.clear()
    page = _page("http://frontend/chat")
    throttled = MagicMock(status=429, ok=False)
    throttled.headers = {"retry-after": "1"}
    success = MagicMock(status=200, ok=True)
    page.request.post.side_effect = [throttled, success]

    with patch("tests.e2e.login_admission_helpers.time.sleep") as sleep:
        auth_helpers._do_api_login(
            page,
            "http://frontend",
            {"username": "shared-e2e-user", "password": "password"},
        )

    assert page.request.post.call_count == 2
    sleep.assert_called_once_with(1)


def test_login_does_not_retry_429_without_valid_retry_after() -> None:
    page = _page()
    throttled = MagicMock(status=429, ok=False)
    throttled.headers = {"retry-after": "later"}
    page.request.post.return_value = throttled

    try:
        auth_helpers._do_api_login(
            page,
            "http://frontend",
            {"username": "shared-e2e-user", "password": "password"},
        )
    except AssertionError as error:
        assert "status 429" in str(error)
    else:
        raise AssertionError("Expected unbounded or malformed Retry-After to fail")

    page.request.post.assert_called_once()
