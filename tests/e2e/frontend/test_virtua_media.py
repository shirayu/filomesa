"""Browser acceptance for the user media virtual list task."""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import Page, Route, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.frontend.virtua_fixtures import MEDIA_FIXTURE_ITEM_COUNT, install_media_fixture

MOUNT_MAX = 80


def install_media_capable_model_fixture(page: Page) -> None:
    def fulfill_models(route: Route) -> None:
        payload = {
            "models": [
                {
                    "id": "virtua-media-model",
                    "name": "Virtua media model",
                    "created": 0,
                    "object": "model",
                    "owned_by": "virtua-fixture",
                    "provider": "virtua-fixture",
                    "provider_name": "Virtua fixture",
                    "model_family": "virtua",
                    "canonical_model_key": "mk1:virtua-media-model:aaaaaaaa",
                    "model_match_key": "mm1:virtua-media-model",
                    "capabilities": {"image_input": "supported"},
                    "supports_model_management": False,
                }
            ],
            "partial_errors": None,
        }
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(payload),
        )

    page.route("**/api/models", fulfill_models)


@pytest.mark.e2e
def test_media_table_contract(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Keep the table fallback bounded to its existing semantic scroll owner."""
    install_media_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/media")

    table = page.get_by_role("table", name="My media assets")
    table_rows = page.get_by_test_id("virtua-media-table-row")
    expect(table).to_be_visible()
    expect(table_rows.first).to_be_visible()
    expect(table.locator("tbody")).to_have_count(1)
    expect(table.locator("tbody tr").first).to_have_attribute("data-testid", "virtua-media-table-row")

    table_container = table.locator("xpath=..")
    assert table_container.evaluate(
        "element => element.scrollHeight === element.clientHeight && element.scrollTop === 0"
    )
    assert table_container.evaluate("element => getComputedStyle(element).maxHeight") == "none"

    for _ in range(3):
        load_more = page.get_by_role("button", name="Load more")
        expect(load_more).to_be_visible()
        expected_count = min(table_rows.count() + 50, MEDIA_FIXTURE_ITEM_COUNT)
        load_more.click()
        expect(table_rows).to_have_count(expected_count)

    expect(table_rows).to_have_count(MEDIA_FIXTURE_ITEM_COUNT)
    first_download = table_rows.first.get_by_role("button", name="Download")
    first_download.focus()
    expect(first_download).to_be_focused()


@pytest.mark.e2e
def test_media_library_picker_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Keep the media picker on one VList owner through paging and selection."""
    install_media_fixture(page)
    install_media_capable_model_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model=virtua-media-model")

    page.get_by_role("button", name="Add attachment").click()
    page.get_by_role("menuitem", name="Choose from media library").click()

    picker = page.get_by_role("dialog", name="Media library")
    expect(picker).to_be_visible()
    scroll_owner = page.get_by_test_id("virtua-media-picker-scroll-owner")
    row_probe = page.get_by_test_id("virtua-media-picker-row")
    expect(scroll_owner).to_be_visible()
    expect(row_probe.first).to_be_visible()
    initial_count = row_probe.count()
    assert 0 < initial_count <= MOUNT_MAX

    first_row = row_probe.first.get_by_role("button")
    first_row.focus()
    expect(first_row).to_be_focused()

    scroll_owner.hover()
    page.mouse.wheel(0, 2_000)
    page.wait_for_function(
        "el => el.scrollTop > 0",
        arg=scroll_owner.element_handle(),
    )
    scroll_top_before_load_more = scroll_owner.evaluate("element => element.scrollTop")
    assert scroll_top_before_load_more > 0

    for _ in range(3):
        load_more = picker.get_by_role("button", name="Load more")
        expect(load_more).to_be_visible()
        load_more.click()
        expect(row_probe.first).to_be_visible()
        assert 0 < row_probe.count() <= MOUNT_MAX
        scroll_top_after_load_more = scroll_owner.evaluate("element => element.scrollTop")
        assert scroll_top_after_load_more >= scroll_top_before_load_more

    assert row_probe.count() <= MOUNT_MAX
    scroll_owner.hover()
    page.mouse.wheel(0, 20_000)
    last_row = page.locator(
        '[data-testid="virtua-media-picker-row"][data-media-asset-id="00000000-0000-4000-8000-000000000200"]'
    )
    expect(last_row).to_be_visible()
    last_button = last_row.get_by_role("button")
    last_button.focus()
    expect(last_button).to_be_focused()
    picker.get_by_role("button", name="Close").click()
    expect(picker).not_to_be_visible()
    expect(picker).not_to_be_attached()
