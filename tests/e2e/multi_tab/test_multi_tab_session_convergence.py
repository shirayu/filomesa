"""Representative E2E tests for multi-tab session and logout convergence."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_fresh_as_user

from .helpers import (
    create_isolated_user,
    create_session,
    expect_login,
    expect_session_deleted,
    expect_session_title_saved,
    fill_session_title_input,
    new_tab_from,
    prepare_page,
    session_list_item,
    session_url,
)


@pytest.mark.e2e
def test_logout_in_one_tab_redirects_the_other_tab_to_login(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
) -> None:
    """A production logout action clears authenticated state in every open tab."""
    isolated_credentials = create_isolated_user(frontend_url, admin_credentials)
    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, isolated_credentials)
    tab_b = new_tab_from(tab_a)
    tab_b.goto(f"{frontend_url}/chat")
    expect(tab_b).not_to_have_url(re.compile(r".*/login(?:\?.*)?$"))

    tab_a.get_by_test_id("logout-button").click()
    tab_a.get_by_test_id("intent-alert-dialog-primary-action").click()

    expect_login(tab_a)
    expect_login(tab_b)


@pytest.mark.e2e
def test_chat_title_update_and_delete_converge_across_tabs(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    """Production chat title/delete actions converge the other tab through runtime hints and refetch."""
    initial_title = "Multi tab initial title"
    updated_title = "Multi tab synced title"

    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, test_user_credentials)
    session_id, _revision = create_session(tab_a, frontend_url, initial_title)
    tab_a.goto(session_url(frontend_url, session_id))
    expect(tab_a.get_by_text(initial_title, exact=True).first).to_be_visible(timeout=20_000)
    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(tab_b.get_by_text(initial_title, exact=True).first).to_be_visible(timeout=20_000)

    session_item = session_list_item(tab_a, session_id)
    session_item.hover()
    session_item.get_by_test_id("chat-session-edit-title-button").click(timeout=5_000)
    fill_session_title_input(tab_a, updated_title)
    expect_session_title_saved(
        tab_a, session_id, lambda: tab_a.get_by_role("button", name="Save", exact=True).click(timeout=5_000)
    )
    expect(tab_b.get_by_text(updated_title, exact=True).first).to_be_visible(timeout=20_000)

    session_item = session_list_item(tab_a, session_id)
    session_item.hover()
    session_item.get_by_test_id("chat-session-delete-button").click(timeout=5_000)
    expect_session_deleted(
        tab_a, session_id, lambda: tab_a.get_by_test_id("intent-alert-dialog-primary-action").click()
    )
    expect(tab_b).to_have_url(re.compile(r".*/chat(?:\?.*)?$"), timeout=20_000)
    expect(tab_b.get_by_text(updated_title, exact=True).first).not_to_be_visible(timeout=10_000)
