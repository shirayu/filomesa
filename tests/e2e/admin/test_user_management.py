"""E2E tests for admin user management functionality."""

from uuid import uuid4

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.locators import expect_any_attached, expect_denied

login_as_admin = login_as_user


@pytest.mark.e2e
def test_user_list_visible_to_admin(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Test that admin can view user list.

    This test verifies that:
    - Admin users can access user management page
    - The users table is attached once the page has loaded
    """
    login_as_admin(page, frontend_url, admin_credentials)

    page.goto(f"{frontend_url}/admin/users")
    expect(page).to_have_url(f"{frontend_url}/admin/users")

    expect_any_attached(
        page,
        [page.get_by_test_id("users-table")],
        what="users table on the admin users page",
    )


@pytest.mark.e2e
def test_create_user_button_visible(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Test that create user button is visible to admin.

    This test verifies that:
    - Admin users can see user creation interface
    - Create user button is present (fail-closed on the stable selector)
    """
    login_as_admin(page, frontend_url, admin_credentials)

    page.goto(f"{frontend_url}/admin/users")
    expect(page).to_have_url(f"{frontend_url}/admin/users")

    expect_any_attached(
        page,
        [page.get_by_test_id("users-create-button")],
        what="add user button on the admin users page",
    )


@pytest.mark.e2e
def test_user_expiration_create_update_clear_and_readback(
    page: Page, frontend_url: str, admin_credentials: dict[str, str]
) -> None:
    """Verify expiration management through the UI and the persisted API readback."""
    login_as_admin(page, frontend_url, admin_credentials)
    page.goto(f"{frontend_url}/admin/users")

    username = f"expiry-{uuid4().hex[:10]}"
    created_user_id: str | None = None

    def read_user() -> dict[str, object]:
        response = page.request.get(f"{frontend_url}/api/admin/users?page=0&limit=100")
        assert response.ok, response.text()
        users = response.json()["users"]
        return next(user for user in users if user["username"] == username)

    def find_user_row() -> Locator:
        assert created_user_id is not None
        row = page.locator(f"[data-testid='user-row'][data-user-id='{created_user_id}']")
        next_button = page.get_by_role("button", name="Next")

        for _ in range(100):
            try:
                expect(row.or_(next_button).first).to_be_visible(timeout=10_000)
            except AssertionError as exc:
                raise AssertionError(f"created user row {created_user_id} was not found in the paginated list") from exc

            if row.count() == 1:
                expect(row).to_be_visible(timeout=10_000)
                edit_button = row.get_by_test_id("user-edit-button")
                expect(edit_button).to_be_visible(timeout=10_000)
                return row

            expect(next_button).to_be_visible(timeout=10_000)
            if next_button.is_disabled():
                raise AssertionError(f"created user row {created_user_id} was not found before the last page")
            with page.expect_response(
                lambda response: response.request.method == "GET" and "/api/admin/users" in response.url
            ):
                next_button.click()

        raise AssertionError(f"created user row {created_user_id} exceeded the pagination search limit")

    try:
        page.get_by_test_id("users-create-button").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Username").fill(username)
        dialog.get_by_label("Password").fill("TestPassword123!")
        dialog.get_by_label("Expiration").fill("2035-01-01T12:00")

        with page.expect_response(
            lambda response: response.request.method == "POST" and response.url.endswith("/api/admin/users")
        ) as create_response_info:
            dialog.get_by_role("button", name="Create User").click()
        create_response = create_response_info.value
        assert create_response.status == 201, create_response.text()
        created_user_id = create_response.json()["id"]
        expect(dialog).not_to_be_visible(timeout=10_000)
        created_user = read_user()
        persisted_expiration = created_user["expires_at"]
        assert isinstance(persisted_expiration, str)

        row = find_user_row()

        row.get_by_test_id("user-edit-button").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible(timeout=10_000)
        update_button = dialog.get_by_role("button", name="Update User")
        expect(update_button).to_be_enabled(timeout=10_000)
        with page.expect_response(
            lambda response: (
                response.request.method == "PUT" and response.url.endswith(f"/api/admin/users/{created_user_id}")
            )
        ) as unchanged_update_info:
            update_button.click()
        assert unchanged_update_info.value.status == 200, unchanged_update_info.value.text()
        expect(dialog).not_to_be_visible(timeout=10_000)
        assert read_user()["expires_at"] == persisted_expiration

        row = find_user_row()
        row.get_by_test_id("user-edit-button").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_be_visible(timeout=10_000)
        dialog.get_by_test_id("user-expiration-clear-button").click()
        with page.expect_response(
            lambda response: (
                response.request.method == "PUT" and response.url.endswith(f"/api/admin/users/{created_user_id}")
            )
        ) as clear_update_info:
            dialog.get_by_role("button", name="Update User").click()
        assert clear_update_info.value.status == 200, clear_update_info.value.text()
        expect(dialog).not_to_be_visible(timeout=10_000)
        assert read_user()["expires_at"] is None

        page.reload()
        expect(page.get_by_test_id("users-table")).to_contain_text("No expiration")
    finally:
        if created_user_id is not None:
            delete_response = page.request.delete(
                f"{frontend_url}/api/admin/users/{created_user_id}",
                headers=get_page_csrf_headers(page),
            )
            assert delete_response.ok, delete_response.text()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_modal_footer_stays_reachable_on_compact_touch_viewport(
    page: Page, frontend_url: str, admin_credentials: dict[str, str]
) -> None:
    """Verify standard modal geometry and actions remain reachable on compact touch viewports."""
    login_as_admin(page, frontend_url, admin_credentials)
    page.goto(f"{frontend_url}/admin/users")
    page.get_by_test_id("users-create-button").click()
    page.evaluate("document.documentElement.style.setProperty('--safe-area-inset-bottom', '16px')")

    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    body = dialog.get_by_test_id("modal-body")
    footer = dialog.get_by_test_id("modal-footer")
    expect(body).to_be_visible()
    expect(footer).to_be_visible()

    body.evaluate(
        """element => {
            const fixture = document.createElement('div');
            fixture.dataset.testid = 'modal-long-body-fixture';
            fixture.textContent = 'Long modal body fixture';
            fixture.style.height = '1200px';
            fixture.style.flexShrink = '0';
            element.append(fixture);
        }"""
    )

    assert body.evaluate("element => window.getComputedStyle(element).overflowY") == "auto"
    assert body.evaluate("element => element.scrollHeight > element.clientHeight")

    page.set_viewport_size({"width": 360, "height": 500})
    expect(dialog).to_have_css("max-height", "452px")
    bottom_inset = 16
    viewport_bottom = page.evaluate("window.innerHeight") - bottom_inset

    close_button = dialog.get_by_role("button", name="Close")
    cancel_button = dialog.get_by_role("button", name="Cancel")
    submit_button = dialog.get_by_role("button", name="Create User")
    dialog_box = dialog.bounding_box()
    footer_box = footer.bounding_box()
    close_box = close_button.bounding_box()
    cancel_box = cancel_button.bounding_box()
    submit_box = submit_button.bounding_box()
    assert dialog_box is not None
    assert footer_box is not None
    assert close_box is not None
    assert cancel_box is not None
    assert submit_box is not None
    assert dialog_box["y"] >= 0
    assert dialog_box["y"] + dialog_box["height"] <= viewport_bottom
    assert footer_box["y"] + footer_box["height"] <= viewport_bottom
    assert close_box["y"] + close_box["height"] <= viewport_bottom
    assert cancel_box["y"] + cancel_box["height"] <= viewport_bottom
    assert submit_box["y"] + submit_box["height"] <= viewport_bottom

    close_button.click()
    expect(dialog).not_to_be_visible()

    page.get_by_test_id("users-create-button").click()
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).not_to_be_visible()

    page.get_by_test_id("users-create-button").click()
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Create User").click()
    expect(dialog.get_by_text("Username is required")).to_be_visible()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 1280, "height": 799})
def test_user_modals_do_not_scroll_for_subpixel_rounding(
    page: Page, frontend_url: str, admin_credentials: dict[str, str]
) -> None:
    """Verify short user dialogs do not scroll when odd viewport geometry is used."""
    login_as_admin(page, frontend_url, admin_credentials)
    page.goto(f"{frontend_url}/admin/users")

    page.get_by_test_id("user-edit-button").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    edit_body = dialog.get_by_test_id("modal-body")
    assert edit_body.evaluate("element => element.scrollHeight <= element.clientHeight")
    dialog.get_by_role("button", name="Close").click()
    expect(dialog).not_to_be_visible()

    page.get_by_test_id("user-reset-password-button").first.click()
    expect(dialog).to_be_visible()
    reset_body = dialog.get_by_test_id("modal-body")
    assert reset_body.evaluate("element => element.scrollHeight <= element.clientHeight")


@pytest.mark.e2e
def test_user_edit_button_present(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Test that user edit functionality is present.

    This test verifies that:
    - Admin users can access user edit interface
    - Edit controls are present for the seeded user rows
    """
    login_as_admin(page, frontend_url, admin_credentials)

    page.goto(f"{frontend_url}/admin/users")
    expect(page).to_have_url(f"{frontend_url}/admin/users")

    expect_any_attached(
        page,
        [page.get_by_test_id("user-edit-button")],
        what="per-row user edit control on the admin users page",
    )


@pytest.mark.e2e
def test_user_delete_button_present(page: Page, frontend_url: str, admin_credentials: dict[str, str]) -> None:
    """Test that user delete functionality is present.

    This test verifies that:
    - Admin users can access user deletion interface
    - Delete controls are present for the seeded user rows
    """
    login_as_admin(page, frontend_url, admin_credentials)

    page.goto(f"{frontend_url}/admin/users")
    expect(page).to_have_url(f"{frontend_url}/admin/users")

    expect_any_attached(
        page,
        [page.get_by_test_id("user-delete-button")],
        what="per-row user delete control on the admin users page",
    )


@pytest.mark.e2e
def test_regular_user_cannot_access_admin(page: Page, frontend_url: str, test_user_credentials: dict[str, str]) -> None:
    """Test that regular users cannot access admin panel.

    This test verifies that:
    - Regular users are denied access to admin features
    - Proper authorization is enforced
    """
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/admin/users")
    expect_denied(
        page,
        forbidden_url_part="admin",
        forbidden_locators=[page.get_by_test_id("users-table")],
    )
