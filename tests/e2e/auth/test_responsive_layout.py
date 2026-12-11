"""Browser geometry coverage for the responsive layout contract: chat composer, parameters panel, workflows."""

from uuid import uuid4

import pytest
from playwright.sync_api import ConsoleMessage, Page, Route, expect

from tests.e2e.auth_helpers import get_page_csrf_headers, login_as_user

WORKFLOW_REQUEST_TIMEOUT_MS = 10_000


def _create_browser_workflow(page: Page, frontend_url: str, name: str) -> str:
    workflow_id = str(uuid4())
    response = page.request.post(
        f"{frontend_url}/api/workflows",
        headers=get_page_csrf_headers(page),
        data={
            "workflow": {
                "schema_version": 4,
                "id": workflow_id,
                "name": name,
                "enabled": True,
                "events": [
                    {
                        "id": "e1",
                        "trigger": "trigger.chat.before_stream_start",
                        "steps": [{"id": "s1", "type": "step.set.var", "params": {"name": "k", "value": "v"}}],
                    }
                ],
            }
        },
        timeout=WORKFLOW_REQUEST_TIMEOUT_MS,
    )
    assert response.status == 201, response.text()
    return workflow_id


def _delete_browser_workflow(page: Page, frontend_url: str, workflow_id: str) -> None:
    headers = get_page_csrf_headers(page)
    workflows_response = page.request.get(f"{frontend_url}/api/workflows", headers=headers)
    assert workflows_response.ok, workflows_response.text()
    revision = next(
        item["updated_at"] for item in workflows_response.json()["workflows"] if item["workflow"]["id"] == workflow_id
    )
    response = page.request.delete(
        f"{frontend_url}/api/workflows/{workflow_id}",
        headers=headers,
        data={"expected_updated_at": revision},
        timeout=WORKFLOW_REQUEST_TIMEOUT_MS,
    )
    assert response.ok, response.text()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_chat_composer_keeps_primary_actions_reachable_across_viewports(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    login_as_user(page, frontend_url, test_user_credentials)
    page.goto(f"{frontend_url}/chat")
    page.wait_for_load_state("load")

    composer = page.get_by_label("Chat composer")
    input_box = page.locator('textarea[data-chat-input-mode="compact"]')
    send_button = page.get_by_test_id("chat-send-button")
    attach_menu_button = page.get_by_role("button", name="Add attachment")

    expect(composer).to_be_visible()
    expect(input_box).to_be_visible()
    expect(send_button).to_be_visible()
    expect(attach_menu_button).to_be_visible()

    page.evaluate("document.documentElement.style.setProperty('--safe-area-inset-bottom', '16px')")
    viewport = page.locator(".app-viewport").first
    assert viewport.evaluate("element => getComputedStyle(element).paddingBottom") == "16px"
    assert composer.evaluate("element => getComputedStyle(element).paddingBottom") == "8px"

    for control in (send_button, attach_menu_button):
        box = control.bounding_box()
        assert box is not None
        assert box["width"] >= 44
        assert box["height"] >= 44
        assert box["x"] + box["width"] <= page.evaluate("window.visualViewport?.width ?? window.innerWidth")

    compact_box = composer.bounding_box()
    assert compact_box is not None
    visual_height = page.evaluate("window.visualViewport?.height ?? window.innerHeight")
    assert compact_box["y"] + compact_box["height"] <= visual_height
    assert compact_box["y"] + compact_box["height"] <= visual_height - 16 + 1
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    page.set_viewport_size({"width": 360, "height": 500})
    input_box.focus()
    expect(input_box).to_be_focused()
    compact_keyboard_box = composer.bounding_box()
    assert compact_keyboard_box is not None
    reduced_visual_height = page.evaluate("window.visualViewport?.height ?? window.innerHeight")
    assert compact_keyboard_box["y"] + compact_keyboard_box["height"] <= reduced_visual_height
    for control in (send_button, attach_menu_button):
        box = control.bounding_box()
        assert box is not None
        assert box["y"] + box["height"] <= reduced_visual_height

    page.set_viewport_size({"width": 1440, "height": 900})
    desktop_input = page.locator('textarea[data-chat-input-mode="desktop"]')
    expect(desktop_input).to_be_visible()
    desktop_composer_box = composer.bounding_box()
    assert desktop_composer_box is not None
    assert desktop_composer_box["y"] + desktop_composer_box["height"] <= page.evaluate("window.innerHeight")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 1440, "height": 900})
def test_chat_parameters_panel_peek_pin_and_mobile_sheet_keep_geometry(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
) -> None:
    login_as_user(page, frontend_url, admin_credentials)
    page.evaluate("localStorage.setItem('workflow_panel_open', 'false')")
    page.goto(f"{frontend_url}/chat")
    page.wait_for_load_state("load")

    panel = page.get_by_test_id("chat-parameters-panel")
    message_list = page.get_by_test_id("message-list-scroll-owner")
    expect(panel).to_have_attribute("data-parameters-panel-state", "rail")
    expect(panel).to_have_css("width", "0px")
    message_before = message_list.bounding_box()
    assert message_before is not None

    open_trigger = page.get_by_test_id("chat-parameters-open-trigger")
    expect(open_trigger).to_be_visible()
    open_trigger_box = open_trigger.bounding_box()
    assert open_trigger_box is not None
    page.mouse.move(
        open_trigger_box["x"] + open_trigger_box["width"] / 2,
        open_trigger_box["y"] + open_trigger_box["height"] / 2,
    )
    expect(panel).to_have_attribute("data-parameters-panel-state", "peek")
    expect(page.get_by_test_id("chat-parameters-expanded")).to_be_visible()
    message_after_hover = message_list.bounding_box()
    assert message_after_hover is not None
    assert abs(message_after_hover["x"] - message_before["x"]) <= 1
    assert abs(message_after_hover["width"] - message_before["width"]) <= 1

    pin_button = page.get_by_test_id("chat-parameters-pin")
    pin_button.focus()
    expect(pin_button).to_be_focused()
    pin_button.press("Enter")
    expect(panel).to_have_attribute("data-parameters-panel-state", "pinned")
    expect(panel).to_have_css("width", "320px")
    expect(open_trigger).to_be_hidden()
    pinned_box = panel.bounding_box()
    assert pinned_box is not None
    assert pinned_box["width"] >= 300

    collapse_button = page.get_by_test_id("chat-parameters-collapse")
    collapse_button.click()
    page.mouse.move(300, 300)
    expect(panel).to_have_attribute("data-parameters-panel-state", "rail")
    expect(panel).to_have_css("width", "0px")
    open_trigger.focus()
    expect(open_trigger).to_be_focused()
    expect(panel).to_have_attribute("data-parameters-panel-state", "peek")

    page.set_viewport_size({"width": 360, "height": 667})
    page.evaluate(
        "document.documentElement.style.setProperty('--safe-area-inset-top', '12px');"
        "document.documentElement.style.setProperty('--safe-area-inset-bottom', '16px')"
    )
    navigation_trigger = page.get_by_test_id("mobile-navigation-trigger")
    navigation_trigger.click()
    navigation_sheet = page.get_by_test_id("mobile-navigation-sheet")
    expect(navigation_sheet).to_be_visible()
    navigation_sheet.get_by_role("link", name="Workflows", exact=True).click()

    parameters_sheet = page.get_by_test_id("chat-parameters-sheet")
    expect(parameters_sheet).to_be_visible()
    sheet_box = parameters_sheet.bounding_box()
    assert sheet_box is not None
    viewport_width = page.evaluate("window.visualViewport?.width ?? window.innerWidth")
    viewport_height = page.evaluate("window.visualViewport?.height ?? window.innerHeight")
    assert sheet_box["x"] >= 0
    assert sheet_box["x"] + sheet_box["width"] <= viewport_width
    assert sheet_box["y"] >= 12
    assert sheet_box["y"] + sheet_box["height"] <= viewport_height - 16 + 1
    close_button = parameters_sheet.get_by_role("button", name="Close", exact=True)
    expect(close_button).to_be_visible()
    close_box = close_button.bounding_box()
    assert close_box is not None
    assert close_box["x"] + close_box["width"] <= viewport_width
    assert close_box["y"] + close_box["height"] <= viewport_height - 16 + 1

    workflow_more_actions = parameters_sheet.get_by_role("button", name="More workflow actions", exact=True)
    expect(workflow_more_actions).to_be_visible()
    workflow_more_box = workflow_more_actions.bounding_box()
    assert workflow_more_box is not None
    assert workflow_more_box["width"] >= 44
    assert workflow_more_box["height"] >= 44
    workflow_more_actions.click()
    export_action = page.get_by_role("menuitem", name="Export JSON", exact=True)
    expect(export_action).to_be_visible()
    export_box = export_action.bounding_box()
    assert export_box is not None
    assert export_box["height"] >= 44
    page.keyboard.press("Escape")

    new_workflow = parameters_sheet.get_by_role("button", name="New", exact=True)
    expect(new_workflow).to_be_enabled()
    new_workflow.click()
    editor_dialog = page.get_by_role("dialog")
    expect(editor_dialog).to_be_visible()
    for test_id in (
        "export-workflow-button",
        "import-workflow-button",
        "cancel-workflow-button",
        "save-workflow-button",
    ):
        control = page.get_by_test_id(test_id)
        expect(control).to_be_visible()
        control_box = control.bounding_box()
        assert control_box is not None
        assert control_box["width"] >= 44
        assert control_box["height"] >= 44
    expect(page.get_by_role("tablist")).to_have_css("overflow-x", "auto")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    page.get_by_test_id("cancel-workflow-button").click()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_workflow_manager_and_editor_keep_compact_input_and_local_scroll_contract(
    page: Page,
    frontend_url: str,
    admin_credentials: dict[str, str],
) -> None:
    """Prove Workflow interactions through real touch and keyboard browser paths."""
    csp_console_errors: list[str] = []

    def record_csp_console_error(message: ConsoleMessage) -> None:
        if message.type == "error" and "content security policy" in message.text.lower():
            csp_console_errors.append(message.text)

    page.on("console", record_csp_console_error)
    login_as_user(page, frontend_url, admin_credentials)
    page.evaluate("localStorage.setItem('workflow_panel_open', 'true')")
    workflow_name = f"Responsive browser workflow {uuid4().hex[:8]}"
    workflow_id = _create_browser_workflow(page, frontend_url, workflow_name)
    invalid_workflow_id = str(uuid4())

    def inject_invalid_workflow(route: Route) -> None:
        if route.request.method != "GET":
            route.continue_()
            return
        response = route.fetch()
        payload = response.json()
        payload["invalid_workflows"].append(
            {
                "id": invalid_workflow_id,
                "enabled": True,
                "error_code": "error.validation.fieldInvalid",
                "reason": "Injected invalid workflow fixture",
                "raw_workflow_json": '{"schema_version":2}',
                "created_at": None,
                "updated_at": None,
            }
        )
        route.fulfill(response=response, json=payload)

    page.route("**/api/workflows", inject_invalid_workflow)

    try:
        for viewport_width in (360, 390, 1440):
            viewport_height = 900 if viewport_width == 1440 else 667
            page.set_viewport_size({"width": viewport_width, "height": viewport_height})
            page.goto(f"{frontend_url}/chat")
            page.wait_for_load_state("load")

            if viewport_width <= 390:
                navigation_trigger = page.get_by_test_id("mobile-navigation-trigger")
                navigation_trigger.tap()
                navigation_sheet = page.get_by_test_id("mobile-navigation-sheet")
                expect(navigation_sheet).to_be_visible()
                navigation_sheet.get_by_role("link", name="Workflows", exact=True).tap()
                workflow_surface = page.get_by_test_id("chat-parameters-sheet")
            else:
                workflow_surface = page.get_by_test_id("chat-parameters-panel")

            expect(workflow_surface).to_be_visible()
            expect(workflow_surface.get_by_text(workflow_name, exact=True)).to_be_visible()
            invalid_reason = workflow_surface.get_by_text("Injected invalid workflow fixture", exact=True)
            expect(invalid_reason).to_be_visible()
            invalid_card = invalid_reason.locator("xpath=../../..")
            invalid_details = invalid_card.get_by_role("button", name="Show workflow details", exact=True)
            invalid_details.tap()
            invalid_edit = invalid_card.get_by_role("button", name="Edit", exact=True)
            invalid_delete = invalid_card.get_by_role("button", name="Delete", exact=True)
            for control in (invalid_edit, invalid_delete):
                control_box = control.bounding_box()
                assert control_box is not None
                assert control_box["width"] >= 44
                assert control_box["height"] >= 44
            invalid_edit.tap()
            invalid_editor = page.get_by_test_id("cancel-workflow-button")
            expect(invalid_editor).to_be_visible()
            invalid_editor.tap()
            valid_card = workflow_surface.get_by_text(workflow_name, exact=True).locator("xpath=../../..")

            more_actions = workflow_surface.get_by_role("button", name="More workflow actions", exact=True)
            more_box = more_actions.bounding_box()
            assert more_box is not None
            assert more_box["width"] >= 44
            assert more_box["height"] >= 44
            more_actions.tap()
            export_action = page.get_by_role("menuitem", name="Export JSON", exact=True)
            expect(export_action).to_be_visible()
            export_box = export_action.bounding_box()
            assert export_box is not None
            assert export_box["height"] >= 44
            page.keyboard.press("Escape")

            show_details = valid_card.get_by_role("button", name="Show workflow details", exact=True)
            show_details_box = show_details.bounding_box()
            assert show_details_box is not None
            assert show_details_box["width"] >= 44
            assert show_details_box["height"] >= 44
            show_details.tap()
            hide_details = valid_card.get_by_role("button", name="Hide workflow details", exact=True)
            expect(hide_details).to_be_visible()
            hide_details.focus()
            expect(hide_details).to_be_focused()
            page.keyboard.press("Enter")
            expect(show_details).to_be_visible()
            show_details.focus()
            page.keyboard.press("Enter")
            expect(hide_details).to_be_visible()

            edit_button = valid_card.get_by_role("button", name="Edit", exact=True)
            delete_button = valid_card.get_by_role("button", name="Delete", exact=True)
            for control in (edit_button, delete_button):
                control_box = control.bounding_box()
                assert control_box is not None
                assert control_box["width"] >= 44
                assert control_box["height"] >= 44
                control.focus()
                expect(control).to_be_focused()

            edit_button.focus()
            page.keyboard.press("Enter")
            save_button = page.get_by_test_id("save-workflow-button")
            editor_dialog = save_button.locator("xpath=ancestor::*[@role='dialog']")
            expect(editor_dialog).to_be_visible()

            for test_id in (
                "export-workflow-button",
                "import-workflow-button",
                "cancel-workflow-button",
                "save-workflow-button",
            ):
                control = editor_dialog.get_by_test_id(test_id)
                expect(control).to_be_visible()
                control_box = control.bounding_box()
                assert control_box is not None
                assert control_box["width"] >= 44
                assert control_box["height"] >= 44

            tabs = editor_dialog.get_by_role("tab")
            expect(tabs.first).to_be_visible()
            tabs.first.focus()
            page.keyboard.press("End")
            expect(tabs.last).to_be_focused()

            scroll_metrics = editor_dialog.evaluate(
                """element => {
                    const candidates = [element, ...element.querySelectorAll('*')];
                    const owner = candidates.find(candidate => {
                        const style = window.getComputedStyle(candidate);
                        return ['auto', 'scroll'].includes(style.overflowY) &&
                            candidate.scrollHeight > candidate.clientHeight + 1;
                    });
                    if (!owner) return null;
                    owner.scrollTop = owner.scrollHeight - owner.clientHeight;
                    return {
                        scrollHeight: owner.scrollHeight,
                        clientHeight: owner.clientHeight,
                        overflowY: window.getComputedStyle(owner).overflowY,
                    };
                }"""
            )
            if viewport_width <= 390:
                assert scroll_metrics is not None
                assert scroll_metrics["scrollHeight"] > scroll_metrics["clientHeight"]
                assert scroll_metrics["overflowY"] in ("auto", "scroll")
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

            cancel_button = editor_dialog.get_by_test_id("cancel-workflow-button")
            cancel_button.focus()
            page.keyboard.press("Enter")
            expect(editor_dialog).not_to_be_visible()
            # The editor is controlled by the manager rather than a DialogTrigger;
            # restore the card action focus before continuing the keyboard path.
            edit_button.focus()
            expect(edit_button).to_be_focused()

            delete_button.focus()
            page.keyboard.press("Enter")
            delete_dialog = page.get_by_role("alertdialog")
            expect(delete_dialog).to_be_visible()
            delete_dialog.get_by_role("button", name="Cancel", exact=True).click()
            expect(delete_dialog).not_to_be_visible()
            # IntentAlertDialog is also controlled by manager state; restore the
            # card action focus before the next viewport iteration.
            delete_button.focus()
            expect(delete_button).to_be_focused()
        assert not csp_console_errors, "Unexpected Content Security Policy violations:\n" + "\n".join(
            csp_console_errors
        )
    finally:
        _delete_browser_workflow(page, frontend_url, workflow_id)
