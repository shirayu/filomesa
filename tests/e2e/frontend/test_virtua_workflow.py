"""Browser acceptance for the workflow execution history virtual list task."""

from __future__ import annotations

from uuid import UUID

import pytest
from playwright.sync_api import Page, expect

from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user
from tests.e2e.frontend.virtua_fixtures import (
    WORKFLOW_EXECUTION_FIXTURE_ITEM_COUNT,
    WORKFLOW_EXECUTION_REFRESH_EVENT_ID,
    install_workflow_execution_fixture,
)

MOUNT_MAX = 80


def _create_session(page: Page, frontend_url: str, title: str) -> SessionId:
    response = page.request.post(
        f"{frontend_url}/api/sessions",
        headers=get_page_csrf_headers(page),
        data={"session_title": title, "messages": []},
    )
    assert response.ok, response.text()
    return UUID(response.json()["session"]["id"])


@pytest.mark.e2e
def test_execution_history_contract(
    page: Page, frontend_url: str, worker_test_user_credentials: dict[str, str]
) -> None:
    """Keep the execution history panel on one VList owner through paging, refresh, and detail focus."""
    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = _create_session(page, frontend_url, "virtua workflow execution contract")
    fixture_state = install_workflow_execution_fixture(page, session_id)

    page.goto(f"{frontend_url}/chat/{session_id}")
    execution_tab = page.get_by_role("tab", name="Execution")
    execution_tab.click()
    expect(execution_tab).to_have_attribute("aria-selected", "true")

    execution_panel = page.get_by_role("tabpanel", name="Execution")
    scroll_owner = page.get_by_test_id("workflow-execution-scroll-owner")
    row_probe = page.get_by_test_id("virtua-workflow-row")
    expect(scroll_owner).to_be_visible()
    expect(scroll_owner).to_have_attribute("data-scroll-owner", "workflow-execution")
    assert scroll_owner.evaluate("element => getComputedStyle(element).overflowY") == "auto"

    expect(row_probe.first).to_be_visible()
    initial_count = row_probe.count()
    assert 0 < initial_count <= MOUNT_MAX
    assert initial_count < WORKFLOW_EXECUTION_FIXTURE_ITEM_COUNT

    for expected_cursor, expected_execution_id in (
        ("virtua-workflow-page-1", "00000000-0000-4000-9000-000000000040"),
        ("virtua-workflow-page-2", "00000000-0000-4000-9000-000000000060"),
        ("virtua-workflow-page-3", "00000000-0000-4000-9000-000000000080"),
    ):
        load_more = execution_panel.get_by_role("button", name="Load more")
        expect(load_more).to_be_visible()
        load_more.click()
        added_page_row = page.locator(
            f'[data-testid="virtua-workflow-row"][data-execution-id="{expected_execution_id}"]'
        )
        expect(added_page_row).to_be_visible()
        assert fixture_state.requested_cursors[-1] == expected_cursor
        assert 0 < row_probe.count() <= MOUNT_MAX

    assert fixture_state.requested_cursors[:4] == [
        None,
        "virtua-workflow-page-1",
        "virtua-workflow-page-2",
        "virtua-workflow-page-3",
    ]

    scroll_owner.hover()
    page.mouse.wheel(0, 40_000)
    # started_at descending sort puts the oldest fixture entry (index 0) at the bottom.
    oldest_row = page.locator(
        '[data-testid="virtua-workflow-row"][data-execution-id="00000000-0000-4000-9000-000000000001"]'
    )
    expect(oldest_row).to_be_visible()
    assert row_probe.count() <= MOUNT_MAX

    details_toggle = oldest_row.get_by_text("Steps (0)")
    details_toggle.click()
    expect(oldest_row.locator("details")).to_have_attribute("open", "")
    details_toggle.focus()
    expect(details_toggle).to_be_focused()

    scroll_owner.hover()
    page.mouse.wheel(0, -80_000)
    refresh_button = execution_panel.get_by_role("button", name="Refresh", exact=True)
    expect(refresh_button).to_be_visible()
    newest_row = page.locator(
        '[data-testid="virtua-workflow-row"][data-execution-id="00000000-0000-4000-9000-000000000080"]'
    )
    expect(newest_row).to_contain_text("virtua-workflow-event-079")
    fixture_state.refreshed = True
    refresh_button.click()

    expect(newest_row).to_contain_text(WORKFLOW_EXECUTION_REFRESH_EVENT_ID)
    assert 0 < row_probe.count() <= MOUNT_MAX
    scroll_owner_values = execution_panel.locator("[data-scroll-owner]").evaluate_all(
        "els => els.map(e => e.getAttribute('data-scroll-owner'))"
    )
    assert set(scroll_owner_values) == {"workflow-execution"}
