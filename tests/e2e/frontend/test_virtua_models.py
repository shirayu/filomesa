"""Browser acceptance for model catalog and transfer virtual list surfaces."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.frontend.virtua_fixtures import (
    MODEL_CATALOG_FIXTURE_ITEM_COUNT,
    MODEL_CATALOG_FIXTURE_SAVED_ONLY_COUNT,
    install_model_catalog_fixture,
)

MOUNT_MAX = 80


@pytest.mark.e2e
def test_model_library_contract(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Keep the model library table semantic with bounded fallback behavior."""
    install_model_catalog_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/models")

    rows = page.get_by_test_id("virtua-model-library-row")
    table = page.get_by_role("table")
    expect(table).to_be_visible()
    expect(rows).to_have_count(MODEL_CATALOG_FIXTURE_ITEM_COUNT)
    expect(table.locator("tbody")).to_have_count(1)
    expect(table.locator("tbody tr").first).to_have_attribute("data-testid", "virtua-model-library-row")

    table_container = table.locator("xpath=..")
    assert table_container.evaluate(
        "element => element.scrollHeight === element.clientHeight && element.scrollTop === 0"
    )
    assert table_container.evaluate("element => getComputedStyle(element).maxHeight") == "none"

    search = page.get_by_placeholder("Name, provider, key, notes")
    search.fill("virtua-model-199")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("virtua-model-199")

    search.fill("")
    expect(rows.first).to_be_visible()
    page.get_by_role("switch", name="Bulk label mode").click()
    page.get_by_role("checkbox", name="Select all models").click()
    expect(page.get_by_role("checkbox", name="Select virtua-model-000")).to_be_checked()


@pytest.mark.e2e
def test_model_transfer_target_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Keep target filtering and selection on one VList scroll owner."""
    install_model_catalog_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/models/annotations")

    source_select = page.get_by_role("combobox").first
    source_select.click()
    page.get_by_role("option", name="virtua-model-000 (not available)").click()

    scroll_owner = page.get_by_test_id("model-transfer-target-scroll-owner")
    rows = page.get_by_test_id("virtua-model-target-row")
    expect(scroll_owner).to_be_visible()
    expect(rows.first).to_be_visible()
    initial_count = rows.count()
    assert 0 < initial_count <= MOUNT_MAX

    search = page.get_by_placeholder("Search destinations")
    search.fill("virtua-model-199")
    expect(rows).to_have_count(1)
    target_checkbox = page.get_by_role("checkbox", name="Select virtua-model-199 as a destination")
    target_checkbox.check()
    expect(target_checkbox).to_be_checked()
    expect(page.get_by_role("button", name="Review")).to_be_enabled()


@pytest.mark.e2e
def test_saved_only_table_contract(page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]) -> None:
    """Keep saved-only rows in a semantic bounded table with bulk selection."""
    install_model_catalog_fixture(page)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/models/annotations/orphans")

    table = page.get_by_role("table")
    rows = page.get_by_test_id("virtua-saved-only-row")
    expect(table).to_be_visible()
    expect(rows).to_have_count(MODEL_CATALOG_FIXTURE_SAVED_ONLY_COUNT)
    assert table.locator("tbody").count() == 1

    table_container = table.locator("xpath=..")
    expect(table_container).not_to_have_attribute("data-scroll-owner")
    page.get_by_role("switch", name="Bulk delete mode").click()
    page.get_by_role("checkbox", name="Select all saved annotations").click()
    expect(page.get_by_role("checkbox", name="Select saved annotations for virtua-model-000")).to_be_checked()
