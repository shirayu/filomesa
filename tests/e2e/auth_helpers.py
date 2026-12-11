"""Authentication helpers for E2E tests."""

import re
import time
from urllib.parse import urlsplit

import requests
from playwright.sync_api import APIResponse, Page, StorageState

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
)
from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.login_admission_helpers import post_login_with_retry

LOGIN_TIMEOUT_MS = 10_000
REQUEST_TIMEOUT_SECONDS = 10

# Per-process session cache: username -> storage state captured after first login.
# Each test gets a fresh browser context (function-scoped), so we restore the cached
# state into it rather than re-doing the full UI login flow every time.
_AUTH_CACHE: dict[str, StorageState] = {}

EXPORT_SETTLE_TIMEOUT_SECONDS = 20
EXPORT_SETTLE_POLL_INTERVAL_SECONDS = 0.25


def export_settled_session(page: Page, frontend_url: str, session_id: SessionId) -> APIResponse:
    """Return the session export once canonical history has settled.

    The UI "saved" indicator can precede server-side settlement, so export may answer
    409 `canonicalHistoryRequired` briefly. Only that code is retried; any other
    response is returned for the caller to assert on.
    """
    deadline = time.monotonic() + EXPORT_SETTLE_TIMEOUT_SECONDS
    while True:
        response = page.request.get(
            f"{frontend_url}/api/sessions/{session_id}/export",
            headers=get_page_csrf_headers(page),
        )
        if response.ok or ChatErrorCode.CANONICAL_HISTORY_REQUIRED.value not in response.text():
            return response
        if time.monotonic() >= deadline:
            return response
        time.sleep(EXPORT_SETTLE_POLL_INTERVAL_SECONDS)


def get_page_csrf_headers(page: Page) -> dict[str, str]:
    """Return CSRF and runtime-contract-version headers for a raw `page.request` call.

    `page.request` bypasses the generated frontend client (`api-client.ts`), which
    normally attaches `RUNTIME_CONTRACT_VERSION_HEADER` to every protected mutation.
    Tests that issue raw API requests must attach it here to avoid a spurious
    `runtimeContractVersionMismatch` rejection. It also supplies the page origin that a
    real browser fetch would send as `Origin`, which cookie-backed mutations require.
    """
    page_url = urlsplit(page.url)
    if page_url.scheme not in {"http", "https"} or not page_url.netloc:
        raise AssertionError(f"Page must be on the application origin before raw API calls: {page.url!r}")
    for cookie in page.context.cookies():
        value = cookie.get("value")
        if cookie.get("name") == "filomesa_csrf_token" and isinstance(value, str):
            return {
                "X-CSRF-Token": value,
                "Origin": f"{page_url.scheme}://{page_url.netloc}",
                RUNTIME_CONTRACT_VERSION_HEADER: "1",
            }
    raise AssertionError("CSRF cookie was not available in the browser context")


def login_as_user(page: Page, frontend_url: str, credentials: dict[str, str]) -> None:
    """Log in via API and navigate to the chat page.

    On the first call for a given username the API login flow runs and the
    resulting storage state (cookies + localStorage) is cached in-process.
    Subsequent calls restore the cached state directly into the page's browser
    context, skipping the login request entirely.
    """
    username = credentials["username"]

    if username in _AUTH_CACHE:
        page.context.set_storage_state(_AUTH_CACHE[username])
        page.goto(f"{frontend_url}/chat")
        page.wait_for_load_state("load")
        if "/login" not in page.url.lower():
            return
        _AUTH_CACHE.pop(username, None)

    _do_api_login(page, frontend_url, credentials)
    _AUTH_CACHE[username] = page.context.storage_state()


def login_fresh_as_user(page: Page, frontend_url: str, credentials: dict[str, str]) -> None:
    """Log in without using the per-process storage-state cache.

    The cached state is invalidated first so later tests cannot restore a session
    that this fresh login has replaced or that the test subsequently revokes.
    """
    _AUTH_CACHE.pop(credentials["username"], None)
    _do_api_login(page, frontend_url, credentials)


def _do_api_login(page: Page, frontend_url: str, credentials: dict[str, str]) -> None:
    response = post_login_with_retry(
        lambda: page.request.post(
            f"{frontend_url}/auth/login",
            form={"username": credentials["username"], "password": credentials["password"]},
            headers={"Origin": frontend_url},
            timeout=LOGIN_TIMEOUT_MS,
        ),
        status_code=lambda response: response.status,
        response_headers=lambda response: response.headers,
    )
    assert response.ok, f"Login request failed with status {response.status}: {response.text()}"

    page.goto(f"{frontend_url}/chat")
    page.wait_for_load_state("load")


def make_e2e_worker_username(worker_name: str) -> str:
    """Build a username that isolates xdist workers sharing one E2E server.

    Mirrors make_e2e_provider_id's per-worker isolation: a shared test-user account
    across workers means shared account-scoped state (e.g. model-runtime settings)
    becomes a cross-worker race.
    """
    # regex: justified - collapses any run of characters outside [a-zA-Z0-9_-] into a single hyphen for a safe username
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "-", worker_name).strip("-")
    suffix = normalized or "single"
    return f"e2e-user-{suffix}"


def create_or_reuse_worker_user(
    *,
    frontend_url: str,
    admin_credentials: dict[str, str],
    # lint: primitive-type-exempt - pytest xdist worker isolation key
    worker_id: str,
) -> dict[str, str]:
    """Create (or reuse, if already present from a prior run) a per-worker E2E test user.

    Used by tests that need account-scoped state (model settings, etc.) isolated
    per xdist worker instead of shared across the fixed test_user_credentials account.
    """
    username = make_e2e_worker_username(worker_id)
    password = "TestPassword123!"

    session = requests.Session()
    session.headers["Origin"] = frontend_url
    login_response = post_login_with_retry(
        lambda: session.post(
            f"{frontend_url}/auth/login",
            data={"username": admin_credentials["username"], "password": admin_credentials["password"]},
            timeout=REQUEST_TIMEOUT_SECONDS,
        ),
        status_code=lambda response: response.status_code,
        response_headers=lambda response: response.headers,
    )
    assert login_response.ok, login_response.text

    csrf_token = session.cookies.get("filomesa_csrf_token")
    assert csrf_token is not None
    create_response = session.post(
        f"{frontend_url}/api/admin/users",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": password,
            "role": "user",
        },
        headers={"X-CSRF-Token": csrf_token},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    already_exists = create_response.status_code == 400
    assert create_response.status_code == 201 or already_exists, create_response.text
    return {"username": username, "password": password}
