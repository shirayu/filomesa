"""Representative E2E tests for multi-tab authentication refresh convergence."""

from __future__ import annotations

import json
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import requests
from playwright.sync_api import Page, Response, Route, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_fresh_as_user
from tests.factories import validate_json_array, validate_json_object

from .helpers import (
    REQUEST_TIMEOUT_SECONDS,
    logout_via_ui,
    new_tab_from,
    prepare_page,
)

AUTH_RACE_TIMEOUT_MS = 30_000
AUTH_REFRESH_SCENARIO_MANIFEST = Path(__file__).parents[1] / "fixtures" / "multi_tab_auth_refresh_scenarios.json"

DROP_AUTH_LOGOUT_SCRIPT = """
(() => {
  const NativeBroadcastChannel = window.BroadcastChannel;
  if (!NativeBroadcastChannel) return;
  class DropAuthLogoutChannel extends NativeBroadcastChannel {
    set onmessage(handler) {
      this._handler = handler;
      super.onmessage = handler
        ? (event) => {
            if (event?.data?.type === "auth.logout") return;
            handler(event);
          }
        : null;
    }

    get onmessage() {
      return this._handler ?? null;
    }
  }
  window.BroadcastChannel = DropAuthLogoutChannel;
})();
"""

HIDDEN_VISIBILITY_SCRIPT = """
(() => {
  let currentState = "hidden";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get: () => currentState,
  });
  window.__setE2EVisibility = (nextState) => {
    currentState = nextState;
    document.dispatchEvent(new Event("visibilitychange"));
  };
})();
"""


def auth_refresh_scenarios() -> dict[str, dict[str, object]]:
    document = validate_json_object(json.loads(AUTH_REFRESH_SCENARIO_MANIFEST.read_text(encoding="utf-8")))
    scenarios = validate_json_object(document["scenarios"])
    return {key: validate_json_object(value) for key, value in scenarios.items()}


def auth_error_response(frontend_url: str) -> tuple[int, str]:
    response = requests.post(
        f"{frontend_url}/auth/refresh",
        headers={"Authorization": "Bearer e2e-invalid-refresh-probe", "Origin": frontend_url},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    assert response.status_code == 401, response.text
    assert "error.auth.tokenInvalid" in response.text
    return response.status_code, response.text


def request_path(url: str) -> str:
    return urlsplit(url).path


def is_request(path: str, method: str, expected_path: str, expected_method: str = "GET") -> bool:
    return path == expected_path and method.upper() == expected_method


def show_more_sessions_button(page: Page):
    button = page.get_by_role("button", name="Show More", exact=True).last
    expect(button).to_be_visible(timeout=20_000)
    return button


def seed_pagination_sessions(page: Page, frontend_url: str) -> None:
    for index in range(11):
        response = page.request.post(
            f"{frontend_url}/api/sessions",
            headers=get_page_csrf_headers(page),
            data={"session_title": f"auth refresh barrier session {index}", "messages": []},
        )
        assert response.ok, response.text()


def backend_logout_without_browser_navigation(page: Page, frontend_url: str) -> None:
    cookies: dict[str, str] = {}
    for cookie in page.context.cookies():
        name = cookie.get("name")
        value = cookie.get("value")
        if isinstance(name, str) and isinstance(value, str):
            cookies[name] = value
    csrf_token = cookies.get("filomesa_csrf_token")
    assert csrf_token is not None
    response = requests.post(
        f"{frontend_url}/auth/logout",
        headers=get_page_csrf_headers(page),
        cookies=cookies,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    assert response.status_code == 200, response.text


class AuthRefreshRaceBarrier:
    def __init__(self, losing_page: Page, competing_page: Page, token_error_body: str) -> None:
        self._losing_page = losing_page
        self._competing_page = competing_page
        self._token_error_body = token_error_body
        self._losing_refresh_route: Route | None = None
        self._competing_refresh_route: Route | None = None
        self._losing_me_routes: list[Route] = []
        self._hold_losing_me = False
        self._competing_me_failures_remaining = 1
        self._losing_session_failures_remaining = 1
        self._competing_session_failures_remaining = 1

    @contextmanager
    def install(self, *, fail_competing_refresh: bool) -> Generator[AuthRefreshRaceBarrier]:
        self._hold_losing_me = True

        self._losing_page.route("**/api/sessions**", self._fail_losing_session_request)
        self._losing_page.route("**/auth/refresh", self._hold_losing_refresh)
        self._losing_page.route("**/api/users/me", self._hold_losing_me_request)
        self._competing_page.route("**/api/sessions**", self._fail_competing_session_request)
        self._competing_page.route("**/api/users/me", self._fail_competing_me_once)
        if fail_competing_refresh:
            self._competing_page.route("**/auth/refresh", self._hold_competing_refresh)
        else:
            self._competing_page.route("**/auth/refresh", lambda route: route.continue_())

        try:
            yield self
        finally:
            for route in [self._losing_refresh_route, self._competing_refresh_route, *self._losing_me_routes]:
                if route is None:
                    continue
                try:
                    route.continue_()
                except Exception:
                    pass

    def _fail_losing_session_request(self, route: Route) -> None:
        request = route.request
        if self._losing_session_failures_remaining and is_request(
            request_path(request.url), request.method, "/api/sessions"
        ):
            self._losing_session_failures_remaining -= 1
            route.fulfill(status=401, content_type="application/json", body=self._token_error_body)
            return
        route.continue_()

    def _fail_competing_session_request(self, route: Route) -> None:
        request = route.request
        if self._competing_session_failures_remaining and is_request(
            request_path(request.url), request.method, "/api/sessions"
        ):
            self._competing_session_failures_remaining -= 1
            route.fulfill(status=401, content_type="application/json", body=self._token_error_body)
            return
        route.continue_()

    def _hold_losing_refresh(self, route: Route) -> None:
        if is_request(request_path(route.request.url), route.request.method, "/auth/refresh", "POST"):
            self._losing_refresh_route = route
            return
        route.continue_()

    def _hold_competing_refresh(self, route: Route) -> None:
        if is_request(request_path(route.request.url), route.request.method, "/auth/refresh", "POST"):
            self._competing_refresh_route = route
            return
        route.continue_()

    def _hold_losing_me_request(self, route: Route) -> None:
        if self._hold_losing_me and is_request(request_path(route.request.url), route.request.method, "/api/users/me"):
            self._losing_me_routes.append(route)
            return
        route.continue_()

    def _fail_competing_me_once(self, route: Route) -> None:
        if self._competing_me_failures_remaining and is_request(
            request_path(route.request.url), route.request.method, "/api/users/me"
        ):
            self._competing_me_failures_remaining -= 1
            route.fulfill(status=503, content_type="application/json", body='{"detail":"temporary e2e barrier"}')
            return
        route.continue_()

    def release_losing_refresh(self) -> None:
        route = self._losing_refresh_route
        assert route is not None, "losing refresh request was not held"
        self._losing_refresh_route = None
        route.fulfill(status=401, content_type="application/json", body=self._token_error_body)

    def release_losing_me(self) -> None:
        self._hold_losing_me = False
        routes = self._losing_me_routes
        self._losing_me_routes = []
        for route in routes:
            route.continue_()

    def release_competing_refresh(self) -> None:
        route = self._competing_refresh_route
        assert route is not None, "competing refresh request was not held"
        self._competing_refresh_route = None
        route.continue_()


@pytest.mark.e2e
def test_auth_refresh_rotation_race_recovers_the_losing_tab(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """A stale refresh response recovers through the rotated browser session in another tab."""
    scenario = auth_refresh_scenarios()["auth-refresh-rotation-recovery"]
    for source in validate_json_array(scenario["production_sources"]):
        assert isinstance(source, str), source
        assert (Path(__file__).parents[3] / source).is_file()

    token_error_status, token_error_body = auth_error_response(frontend_url)
    expected = validate_json_object(scenario["expected"])
    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    seed_pagination_sessions(tab_a, frontend_url)
    tab_a.goto(f"{frontend_url}/chat/history")
    expect(tab_a.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)
    show_more_sessions_button(tab_a)

    tab_b = new_tab_from(tab_a)
    tab_b.goto(f"{frontend_url}/chat/history")
    expect(tab_b.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)
    show_more_sessions_button(tab_b)

    barrier = AuthRefreshRaceBarrier(tab_a, tab_b, token_error_body)
    with barrier.install(fail_competing_refresh=False):
        with tab_a.expect_request(
            lambda request: is_request(request_path(request.url), request.method, "/auth/refresh", "POST"),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ):
            show_more_sessions_button(tab_a).click()

        with tab_b.expect_response(
            lambda response: (
                is_request(request_path(response.url), response.request.method, "/auth/refresh", "POST")
                and response.status == 200
            ),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ) as competing_refresh_info:
            show_more_sessions_button(tab_b).click()
        competing_refresh = competing_refresh_info.value

        with tab_a.expect_request(
            lambda request: is_request(request_path(request.url), request.method, "/api/users/me", "GET"),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ):
            barrier.release_losing_refresh()

        with tab_a.expect_response(
            lambda response: (
                is_request(request_path(response.url), response.request.method, "/api/users/me", "GET")
                and response.status == 200
            ),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ) as losing_me_info:
            barrier.release_losing_me()
        losing_me = losing_me_info.value

    assert token_error_status == expected["losing_refresh_status"]
    assert competing_refresh.status == expected["competing_refresh_status"]
    assert losing_me.status == expected["losing_me_status"]
    expect(tab_a.locator('button[title="Logout"]')).to_be_visible(timeout=10_000)
    expect(tab_b.locator('button[title="Logout"]')).to_be_visible(timeout=10_000)
    expect(tab_a.get_by_role("dialog")).not_to_be_attached(timeout=5_000)


@pytest.mark.e2e
def test_auth_refresh_failure_requires_auth_only_after_backend_me_fails(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """A refresh 401 alone does not settle auth; a failed backend /me check shows the expired surface."""
    scenario = auth_refresh_scenarios()["auth-refresh-unrecoverable"]
    for source in validate_json_array(scenario["production_sources"]):
        assert isinstance(source, str), source
        assert (Path(__file__).parents[3] / source).is_file()

    token_error_status, token_error_body = auth_error_response(frontend_url)
    expected = validate_json_object(scenario["expected"])
    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    seed_pagination_sessions(tab_a, frontend_url)
    tab_a.goto(f"{frontend_url}/chat/history")
    expect(tab_a.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)
    show_more_sessions_button(tab_a)

    tab_b = new_tab_from(tab_a)
    tab_b.goto(f"{frontend_url}/chat/history")
    expect(tab_b.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)
    show_more_sessions_button(tab_b)

    barrier = AuthRefreshRaceBarrier(tab_a, tab_b, token_error_body)
    with barrier.install(fail_competing_refresh=False):
        with tab_a.expect_request(
            lambda request: is_request(request_path(request.url), request.method, "/auth/refresh", "POST"),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ):
            show_more_sessions_button(tab_a).click()

        expired_dialog = tab_a.get_by_role("dialog", name="Session expired")
        with tab_a.expect_request(
            lambda request: is_request(request_path(request.url), request.method, "/api/users/me", "GET"),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ):
            backend_logout_without_browser_navigation(tab_a, frontend_url)
            barrier.release_losing_refresh()

        expect(expired_dialog).not_to_be_visible(timeout=1_000)
        with tab_a.expect_response(
            lambda response: (
                is_request(request_path(response.url), response.request.method, "/api/users/me", "GET")
                and response.status == 401
            ),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ) as losing_me_info:
            barrier.release_losing_me()
        losing_me = losing_me_info.value

    assert token_error_status == expected["losing_refresh_status"]
    assert losing_me.status == expected["losing_me_status"]
    expect(expired_dialog).to_be_visible(timeout=AUTH_RACE_TIMEOUT_MS)
    expect(expired_dialog).to_contain_text("Session expired")


@pytest.mark.e2e
def test_missed_auth_logout_converges_on_visibility_recovery(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """A tab that misses auth.logout verifies the backend session on visibility recovery."""
    scenario = auth_refresh_scenarios()["auth-logout-missed-visibility-recovery"]
    for source in validate_json_array(scenario["production_sources"]):
        assert isinstance(source, str), source
        assert (Path(__file__).parents[3] / source).is_file()

    expected = validate_json_object(scenario["expected"])
    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    seed_pagination_sessions(tab_a, frontend_url)
    tab_a.goto(f"{frontend_url}/chat/history")
    expect(tab_a.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)

    tab_b = new_tab_from(tab_a)
    tab_b.add_init_script(DROP_AUTH_LOGOUT_SCRIPT)
    tab_b.add_init_script(HIDDEN_VISIBILITY_SCRIPT)
    tab_b.goto(f"{frontend_url}/chat/history")
    expect(tab_b.locator('button[title="Logout"]')).to_be_visible(timeout=20_000)

    observed_recovery_responses: list[tuple[str, int]] = []

    def record_recovery_response(response: Response) -> None:
        path = request_path(response.url)
        if path in {"/auth/refresh", "/api/users/me"}:
            observed_recovery_responses.append((path, response.status))

    tab_b.on("response", record_recovery_response)
    try:
        with tab_a.expect_response(
            lambda response: (
                is_request(request_path(response.url), response.request.method, "/auth/logout", "POST")
                and response.status == expected["logout_status"]
            ),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ) as logout_info:
            logout_via_ui(tab_a)
        logout_response = logout_info.value

        assert logout_response.status == expected["logout_status"]
        assert request_path(tab_b.url) == expected["route"]
        with tab_b.expect_response(
            lambda response: (
                is_request(request_path(response.url), response.request.method, "/api/users/me", "GET")
                and response.status == expected["recovery_me_status"]
            ),
            timeout=AUTH_RACE_TIMEOUT_MS,
        ):
            tab_b.evaluate("window.__setE2EVisibility('visible')")

        expired_dialog = tab_b.get_by_role("dialog", name="Session expired")
        expect(expired_dialog).to_be_visible(timeout=AUTH_RACE_TIMEOUT_MS)
        expect(expired_dialog).to_contain_text("Session expired")
        assert request_path(tab_b.url) == expected["route"]
        assert ("/auth/refresh", expected["recovery_refresh_status"]) in observed_recovery_responses
        assert ("/api/users/me", expected["recovery_me_status"]) in observed_recovery_responses
        assert expected["final_auth_state"] == "expired"
    finally:
        tab_b.remove_listener("response", record_recovery_response)
        tab_b.close()
