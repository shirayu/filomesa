"""Browser geometry coverage for the shared responsive layout contract: shell, settings, and admin surfaces."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_as_user


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_compact_touch_layout_keeps_viewport_and_primary_target_reachable(
    page: Page,
    frontend_url: str,
) -> None:
    page.goto(f"{frontend_url}/login")
    page.wait_for_load_state("load")
    expect(page.locator("#login-username")).to_be_visible()

    expect(page.locator('meta[name="viewport"]')).to_have_attribute(
        "content",
        "width=device-width, initial-scale=1.0, viewport-fit=cover",
    )

    viewport = page.locator(".app-viewport").first
    viewport_box = viewport.bounding_box()
    assert viewport_box is not None
    assert viewport_box["height"] >= 667

    submit_button = page.get_by_role("button", name="login", exact=False)
    button_box = submit_button.bounding_box()
    assert button_box is not None
    assert button_box["width"] >= 44
    assert button_box["height"] >= 44
    assert button_box["y"] + button_box["height"] <= page.evaluate("window.innerHeight")

    page.set_viewport_size({"width": 360, "height": 500})
    resized_viewport_box = viewport.bounding_box()
    assert resized_viewport_box is not None
    assert resized_viewport_box["height"] >= 500

    page.evaluate("document.documentElement.style.setProperty('--safe-area-inset-bottom', '16px')")
    assert viewport.evaluate("element => window.getComputedStyle(element).paddingBottom") == "16px"

    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_compact_authenticated_shell_navigation_is_reachable(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    login_as_user(page, frontend_url, test_user_credentials)
    page.goto(f"{frontend_url}/settings")
    page.wait_for_load_state("load")

    navigation_trigger = page.get_by_test_id("mobile-navigation-trigger")
    expect(navigation_trigger).to_have_count(1)
    navigation_trigger.click()

    navigation_sheet = page.get_by_test_id("mobile-navigation-sheet")
    expect(navigation_sheet).to_be_visible()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_compact_shell_sticky_contexts_keep_scroll_owners_separate(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    login_as_user(page, frontend_url, test_user_credentials)

    page.goto(f"{frontend_url}/settings")
    page.wait_for_load_state("load")

    global_header = page.get_by_test_id("global-mobile-header")
    page_scroll = page.get_by_test_id("page-scroll-container")
    page_chrome = page.get_by_test_id("page-chrome")
    expect(global_header).to_have_count(1)
    expect(page_scroll).to_have_count(1)
    expect(page_chrome).to_have_count(1)

    page_scroll.evaluate("element => { element.scrollTop = Math.min(120, element.scrollHeight); }")
    global_box = global_header.bounding_box()
    page_chrome_box = page_chrome.bounding_box()
    assert global_box is not None
    assert page_chrome_box is not None
    assert page_chrome_box["y"] >= global_box["y"] + global_box["height"] - 1
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    page.goto(f"{frontend_url}/chat")
    page.wait_for_load_state("load")

    global_header = page.get_by_test_id("global-mobile-header")
    chat_header = page.get_by_test_id("chat-layout-header")
    chat_scroll = page.get_by_test_id("message-list-scroll-owner")
    expect(global_header).to_have_count(1)
    expect(chat_header).to_have_count(1)
    expect(chat_scroll).to_have_count(1)
    chat_scroll.evaluate("element => { element.scrollTop = Math.min(120, element.scrollHeight); }")

    global_box = global_header.bounding_box()
    chat_header_box = chat_header.bounding_box()
    chat_scroll_box = chat_scroll.bounding_box()
    assert global_box is not None
    assert chat_header_box is not None
    assert chat_scroll_box is not None
    assert chat_header_box["y"] >= global_box["y"] + global_box["height"] - 1
    assert chat_scroll_box["y"] >= chat_header_box["y"] + chat_header_box["height"] - 1
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_settings_and_admin_controls_keep_responsive_reachability(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
) -> None:
    """Verify representative Settings and Admin controls at compact and desktop widths."""
    login_as_user(page, frontend_url, admin_credentials)

    for viewport_width in (360, 390, 1440):
        page.set_viewport_size({"width": viewport_width, "height": 667})

        page.goto(f"{frontend_url}/settings/display")
        page.locator("#timezone").wait_for(state="visible")
        timezone = page.locator("#timezone")
        timezone_box = timezone.bounding_box()
        assert timezone_box is not None
        if viewport_width in (360, 390):
            assert timezone_box["width"] >= 44
            assert timezone_box["height"] >= 44
        timezone.focus()
        expect(timezone).to_be_focused()
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

        current_timezone = timezone.inner_text().strip()
        timezone.click()
        option_name = "UTC" if current_timezone != "UTC" else "Local Time"
        page.get_by_role("option", name=option_name, exact=True).click()
        # Radix Select restores focus to the trigger asynchronously as its
        # popup unmounts (onUnmountAutoFocus). Waiting for that restore to
        # land here avoids a race where it steals focus back from a later
        # discard.focus() call under CPU contention (e.g. parallel workers).
        expect(timezone).to_be_focused()

        unsaved = page.get_by_text("Unsaved", exact=True)
        discard = page.get_by_role("button", name="Discard", exact=True)
        save = page.get_by_role("button", name="Save", exact=True)
        expect(unsaved).to_be_visible()
        expect(discard).to_be_enabled()
        expect(save).to_be_enabled()
        discard_box = discard.bounding_box()
        save_box = save.bounding_box()
        assert discard_box is not None
        assert save_box is not None
        if viewport_width in (360, 390):
            assert discard_box["width"] >= 44
            assert discard_box["height"] >= 44
            assert save_box["width"] >= 44
            assert save_box["height"] >= 44
        discard.focus()
        expect(discard).to_be_focused()
        discard.click()
        discard_dialog = page.get_by_role("alertdialog")
        expect(discard_dialog).to_be_visible()
        discard_dialog.get_by_test_id("intent-alert-dialog-primary-action").click()
        expect(unsaved).not_to_be_visible()

        page.goto(f"{frontend_url}/admin/users")
        users_table = page.get_by_test_id("users-table")
        create_button = page.get_by_test_id("users-create-button")
        expect(users_table).to_be_visible()
        expect(create_button).to_be_visible()

        if viewport_width in (360, 390):
            row_actions = page.get_by_test_id("user-actions-menu").first
            expect(row_actions).to_be_visible()
            controls = (create_button, row_actions)
            row_actions_box = row_actions.bounding_box()
            assert row_actions_box is not None
            assert row_actions_box["width"] >= 44
            assert row_actions_box["height"] >= 44
            row_actions.focus()
            expect(row_actions).to_be_focused()
            row_actions.click()
            expect(page.get_by_role("menuitem", name="Edit", exact=True)).to_be_visible()
            expect(page.get_by_role("menuitem", name="Delete", exact=True)).to_be_visible()
            page.keyboard.press("Escape")
            # Radix DropdownMenu restores focus to its trigger asynchronously
            # as the menu unmounts. Wait for that restore before focusing the
            # next control so it cannot steal focus back under CPU contention.
            expect(row_actions).to_be_focused()
        else:
            edit_button = page.get_by_test_id("user-edit-button").first
            delete_button = page.get_by_test_id("user-delete-button").first
            expect(edit_button).to_be_visible()
            expect(delete_button).to_be_visible()
            controls = (create_button, edit_button, delete_button)
            edit_button.focus()
            expect(edit_button).to_be_focused()

        for control in controls:
            control_box = control.bounding_box()
            assert control_box is not None
            if viewport_width in (360, 390):
                assert control_box["width"] >= 44
                assert control_box["height"] >= 44
        create_button.focus()
        expect(create_button).to_be_focused()
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_compact_table_and_tabs_keep_local_overflow_and_keyboard_continuity(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
) -> None:
    login_as_user(page, frontend_url, admin_credentials)

    for viewport_width in (360, 390, 1440):
        page.set_viewport_size({"width": viewport_width, "height": 667})

        page.goto(f"{frontend_url}/admin/users")
        page.wait_for_load_state("load")
        users_table = page.get_by_test_id("users-table")
        expect(users_table).to_be_attached()

        table_metrics = users_table.locator("xpath=..").evaluate(
            """element => ({
                scrollWidth: element.scrollWidth,
                clientWidth: element.clientWidth,
                overflowY: getComputedStyle(element).overflowY,
            })"""
        )
        assert table_metrics["scrollWidth"] >= table_metrics["clientWidth"]
        assert table_metrics["overflowY"] in ("auto", "visible")
        if viewport_width == 360:
            assert table_metrics["scrollWidth"] > table_metrics["clientWidth"]
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

        if viewport_width == 360:
            users_table.locator("tbody").evaluate(
                """tbody => {
                    for (let index = 0; index < 40; index += 1) {
                        const row = document.createElement('tr');
                        row.innerHTML = '<td>fixture-id-' + index + '</td><td>fixture-user-' + index + '</td>' +
                            '<td>fixture@example.test</td><td>user</td><td>Active</td><td>2026-01-01</td><td></td>';
                        tbody.append(row);
                    }
                }"""
            )
            table_container = users_table.locator("xpath=..")
            table_header = users_table.get_by_role("columnheader", name="Username", exact=True)
            assert table_container.get_attribute("data-scroll-owner") is None
            table_container.hover()
            page_scroll_before = page.get_by_test_id("page-scroll-container").evaluate("element => element.scrollTop")
            page_scroll_maximum = page.get_by_test_id("page-scroll-container").evaluate(
                "element => element.scrollHeight - element.clientHeight"
            )
            page.mouse.wheel(0, 600)
            page_scroll_container = page.get_by_test_id("page-scroll-container")
            expect(page_scroll_container).to_have_js_property(
                "scrollTop",
                min(600, page_scroll_maximum - page_scroll_before) + page_scroll_before,
            )
            assert table_container.evaluate("element => element.scrollTop") == 0
            expect(table_header).to_be_visible()

        page.goto(f"{frontend_url}/admin/api-keys")
        page.wait_for_load_state("load")
        tab_list = page.get_by_role("tablist")
        expect(tab_list).to_be_visible()
        tabs = tab_list.get_by_role("tab")
        tabs.evaluate_all("elements => elements.forEach(element => element.style.minWidth = '240px')")
        tab_metrics = tab_list.evaluate(
            """element => {
                const active = element.querySelector('[role="tab"][aria-selected="true"]');
                if (!active) throw new Error('selected tab was not rendered');
                const listBox = element.getBoundingClientRect();
                const activeBox = active.getBoundingClientRect();
                return {
                    activeVisible: activeBox.left >= listBox.left && activeBox.right <= listBox.right,
                    display: getComputedStyle(element).display,
                    flexWrap: getComputedStyle(element).flexWrap,
                    overflowX: getComputedStyle(element).overflowX,
                    scrollWidth: element.scrollWidth,
                    clientWidth: element.clientWidth,
                };
            }"""
        )
        assert tab_metrics["activeVisible"] is True
        assert tab_metrics["display"] == "flex"
        assert tab_metrics["flexWrap"] == "nowrap"
        assert tab_metrics["overflowX"] == "auto"
        if viewport_width in (360, 390):
            assert tab_metrics["scrollWidth"] > tab_metrics["clientWidth"]
        else:
            assert tab_metrics["scrollWidth"] == tab_metrics["clientWidth"]

        first_tab = tabs.nth(0)
        second_tab = tabs.nth(1)
        first_tab.focus()
        first_tab.press("ArrowRight")
        expect(second_tab).to_be_focused()
        expect(second_tab).to_have_attribute("aria-selected", "true")
        second_box = second_tab.bounding_box()
        list_box = tab_list.bounding_box()
        assert second_box is not None
        assert list_box is not None
        assert list_box["x"] <= second_box["x"]
        assert second_box["x"] + second_box["width"] <= list_box["x"] + list_box["width"]
        second_tab.press("Home")
        expect(first_tab).to_be_focused()
        expect(first_tab).to_have_attribute("aria-selected", "true")
        first_tab.press("End")
        expect(second_tab).to_be_focused()
        expect(second_tab).to_have_attribute("aria-selected", "true")
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
