"""Browser acceptance for page-owned vertical table scrolling."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.frontend.virtua_fixtures import MODEL_CATALOG_FIXTURE_ITEM_COUNT, install_model_catalog_fixture


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 1280, "height": 720})
def test_wide_model_table_scrolls_with_its_page(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Use a fixed long table and real wheel input to observe both scroll axes."""
    install_model_catalog_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.set_viewport_size({"width": 1280, "height": 720})
    page.goto(f"{frontend_url}/models")

    rows = page.get_by_test_id("virtua-model-library-row")
    expect(rows).to_have_count(MODEL_CATALOG_FIXTURE_ITEM_COUNT)
    table = page.get_by_role("table")
    table_container = table.locator("xpath=..").first
    page_container = page.get_by_test_id("page-scroll-container")

    table.evaluate("element => element.style.minWidth = '1800px'")
    scroll_metrics = table_container.evaluate(
        """element => ({
            scrollHeight: element.scrollHeight,
            clientHeight: element.clientHeight,
            maxHeight: getComputedStyle(element).maxHeight,
        })"""
    )
    assert scroll_metrics["scrollHeight"] == scroll_metrics["clientHeight"]
    assert scroll_metrics["maxHeight"] == "none"
    assert table_container.evaluate("element => element.scrollWidth > element.clientWidth")

    page_scroll_before = page_container.evaluate("element => element.scrollTop")
    page_scroll_expected = (
        min(
            900,
            page_container.evaluate("element => element.scrollHeight - element.clientHeight") - page_scroll_before,
        )
        + page_scroll_before
    )
    page_container.hover(position={"x": 16, "y": 360})
    page.mouse.wheel(0, 900)
    expect(page_container).to_have_js_property("scrollTop", page_scroll_expected)
    assert table_container.evaluate("element => element.scrollTop") == 0

    box = table_container.bounding_box()
    assert box is not None
    left = max(box["x"], 0)
    right = min(box["x"] + box["width"], 1280)
    top = max(box["y"], 0)
    bottom = min(box["y"] + box["height"], 720)
    assert right > left and bottom > top
    page.mouse.move((left + right) / 2, (top + bottom) / 2)
    horizontal_scroll_expected = min(
        900,
        table_container.evaluate("element => element.scrollWidth - element.clientWidth"),
    )
    page.mouse.wheel(900, 0)
    expect(table_container).to_have_js_property("scrollLeft", horizontal_scroll_expected)
