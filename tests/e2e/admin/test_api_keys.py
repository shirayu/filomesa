"""E2E tests for API key management functionality."""

import uuid

import pytest
from playwright.sync_api import Locator, Page, Response, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.locators import expect_any_attached, expect_any_visible

_API_KEYS_URL = "/api/admin/keys?offset=0&limit=100"


def _read_api_key(page: Page, frontend_url: str, api_key_id: str) -> dict[str, object]:
    response = page.request.get(f"{frontend_url}{_API_KEYS_URL}")
    assert response.ok, f"API key list read failed with status {response.status}: {response.text()}"
    api_keys = response.json()["api_keys"]
    api_key = next((item for item in api_keys if item["id"] == api_key_id), None)
    assert api_key is not None, f"created API key {api_key_id} was missing from the admin readback"
    return api_key


@pytest.mark.e2e
def test_api_key_list_visible(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Keep an independent browser and server-backed API key list journey."""
    login_as_user(page, frontend_url, admin_credentials)

    page.goto(f"{frontend_url}/admin/api-keys")
    expect(page).to_have_url(f"{frontend_url}/admin/api-keys")

    expect_any_attached(
        page,
        [page.get_by_test_id("api-keys-table"), page.get_by_test_id("api-keys-empty-state")],
        what="API key table or empty state on the admin API keys page",
    )


@pytest.mark.e2e
def test_api_key_create_and_revoke_lifecycle(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Create a key through the production form, deactivate it, and read back its inactive state."""
    login_as_user(page, frontend_url, admin_credentials)
    page.goto(f"{frontend_url}/admin/api-keys")
    expect(page).to_have_url(f"{frontend_url}/admin/api-keys")

    create_button = expect_any_attached(
        page,
        [page.get_by_test_id("api-keys-create-button")],
        what="API key create button on the admin API keys page",
    )
    expect_any_attached(
        page,
        [page.get_by_test_id("api-key-deactivate-button"), page.get_by_test_id("api-keys-empty-state")],
        what="an existing API key deactivate control or the legitimate empty state",
    )

    created_name = f"e2e-lifecycle-{uuid.uuid4().hex[:12]}"
    created_api_key_id: str | None = None
    try:
        create_button.click()
        name_input = expect_any_visible(
            page,
            [page.get_by_test_id("api-key-create-name-input")],
            what="API key name input in the create dialog",
        )
        name_input.fill(created_name)
        expect_any_attached(
            page,
            [page.get_by_test_id("api-key-scope-selector")],
            what="API key scope selector in the create dialog",
        )
        page.locator("#scope-user").click()
        expect_any_attached(
            page,
            [page.get_by_test_id("api-key-create-form")],
            what="API key create form",
        )

        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith("/auth/keys")
        ) as create_response_info:
            page.locator("button[type='submit'][form='api-key-create-form']").click()
        create_response: Response = create_response_info.value
        assert create_response.status == 200, (
            f"API key creation failed with status {create_response.status}: {create_response.text()}"
        )
        created_payload = create_response.json()
        api_key_id = created_payload["info"]["id"]
        assert isinstance(api_key_id, str) and api_key_id
        created_api_key_id = api_key_id
        created_secret = created_payload["api_key"]
        assert created_secret
        assert created_payload["info"]["name"] == created_name
        assert created_payload["info"]["scope"] == "user"

        copy_button = expect_any_visible(
            page,
            [page.get_by_test_id("api-key-copy-button")],
            what="created API key copy control in the success dialog",
            timeout=10_000,
        )
        secret_input = page.get_by_role("dialog").locator("input[type='password']")
        expect(secret_input).to_have_value(created_secret)
        expect(copy_button).to_be_visible()
        page.get_by_role("dialog").get_by_test_id("modal-footer").get_by_role(
            "button", name="Close", exact=True
        ).click()

        created_row: Locator = page.get_by_role("row").filter(has_text=created_api_key_id)
        expect(created_row).to_be_visible(timeout=10_000)
        deactivate_button = expect_any_attached(
            page,
            [created_row.get_by_test_id("api-key-deactivate-button")],
            what=f"deactivate control for created API key {created_api_key_id}",
        )
        deactivate_button.click()
        confirm_button = page.get_by_role("button", name="Deactivate", exact=True)
        expect(confirm_button).to_be_visible()
        with page.expect_response(
            lambda response: (
                response.request.method == "DELETE" and response.url.endswith(f"/auth/keys/{created_api_key_id}")
            )
        ) as deactivate_response_info:
            confirm_button.click()
        deactivate_response: Response = deactivate_response_info.value
        assert deactivate_response.ok, (
            f"API key deactivation failed with status {deactivate_response.status}: {deactivate_response.text()}"
        )
        assert deactivate_response.json()["deactivated_key_id"] == created_api_key_id

        page.reload()
        page.get_by_role("tab", name="Inactive").click()
        inactive_row: Locator = page.get_by_role("row").filter(has_text=created_api_key_id)
        expect(inactive_row).to_be_visible(timeout=10_000)
        expect(inactive_row).to_contain_text("Inactive")
        expect(inactive_row.get_by_test_id("api-key-deactivate-button")).to_have_count(0)
        assert _read_api_key(page, frontend_url, created_api_key_id)["is_active"] is False
    finally:
        if created_api_key_id is not None:
            persisted_api_key = _read_api_key(page, frontend_url, created_api_key_id)
            if persisted_api_key["is_active"] is True:
                cleanup_response = page.request.delete(
                    f"{frontend_url}/auth/keys/{created_api_key_id}",
                    headers=get_page_csrf_headers(page),
                )
                assert cleanup_response.ok, (
                    f"API key cleanup failed with status {cleanup_response.status}: {cleanup_response.text()}"
                )
