"""Browser geometry coverage for the Media responsive interaction contract."""

import json

import pytest
from playwright.sync_api import Page, Route, expect

from tests.e2e.auth_helpers import login_as_user


def _media_item(
    *, media_id: str, status: str, state: str, name: str, source_size: int, stored_size: int, created_at: str
) -> dict[str, object]:
    has_variant = status == "in_use"
    return {
        "media_asset_id": media_id,
        "status": status,
        "state": state,
        "purpose": "vision",
        "display_name": name,
        "source_size_bytes": source_size,
        "original_variant_size_bytes": stored_size,
        "stored_size_bytes": stored_size,
        "created_at": created_at,
        "content_type": "image/png",
        "expires_at": "2026-01-04T03:04:05Z" if status == "temporary" else None,
        "preview_url": None,
        "download_url": f"/api/media/assets/{media_id}/content?representation=download",
        "referenced_session_count": 1 if status == "in_use" else 0,
        "image_properties": {"width": 200, "height": 150} if has_variant else None,
        "audio_properties": None,
        "variants": (
            [
                {
                    "kind": "thumbnail",
                    "content_type": "image/avif",
                    "size_bytes": 512,
                    "image_properties": {"width": 80, "height": 60},
                    "audio_properties": None,
                }
            ]
            if has_variant
            else []
        ),
    }


def _install_media_fixture(page: Page) -> None:
    media_response: dict[str, object] = {
        "items": [
            _media_item(
                media_id="00000000-0000-4000-8000-000000000001",
                status="in_use",
                state="persistent",
                name="responsive-in-use.png",
                source_size=2048,
                stored_size=1024,
                created_at="2026-01-02T03:04:05Z",
            ),
            _media_item(
                media_id="00000000-0000-4000-8000-000000000002",
                status="temporary",
                state="temporary",
                name="responsive-temporary.png",
                source_size=4096,
                stored_size=2048,
                created_at="2026-01-03T03:04:05Z",
            ),
            _media_item(
                media_id="00000000-0000-4000-8000-000000000003",
                status="unreferenced",
                state="persistent",
                name="responsive-unused.png",
                source_size=8192,
                stored_size=4096,
                created_at="2026-01-04T03:04:05Z",
            ),
        ],
        "next_cursor": None,
        "summary": {
            "total_source_size_bytes": 14336,
            "total_original_variant_size_bytes": 7168,
            "total_stored_size_bytes": 7160,
            "total_variants_count": 1,
            "temporary_count": 1,
            "in_use_count": 1,
            "unreferenced_count": 1,
            "vision_count": 3,
            "audio_count": 0,
            "document_count": 0,
        },
    }

    def handle_media(route: Route) -> None:
        path = route.request.url.split("?", 1)[0]
        if path.endswith("/api/media"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps(media_response))
            return
        if path.endswith("/api/media/assets/00000000-0000-4000-8000-000000000001/references"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"items": []}))
            return
        route.continue_()

    page.route("**/api/media**", handle_media)


def _assert_media_surface(page: Page, *, compact: bool) -> None:
    table = page.locator("table").filter(has_text="responsive-in-use.png")
    row = page.locator("tbody tr").filter(has_text="responsive-in-use.png")
    expect(table).to_be_visible()
    expect(row).to_be_visible()

    table_container = table.locator("xpath=..").first
    table_metrics = table_container.evaluate(
        """element => ({
            scrollWidth: element.scrollWidth,
            clientWidth: element.clientWidth,
            overflowX: getComputedStyle(element).overflowX,
        })"""
    )
    assert table_metrics["scrollWidth"] >= table_metrics["clientWidth"]
    assert table_metrics["overflowX"] == "auto"
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    row_buttons = row.get_by_role("button")
    for index in range(row_buttons.count()):
        box = row_buttons.nth(index).bounding_box()
        assert box is not None
        if compact:
            assert box["width"] >= 44
            assert box["height"] >= 44

    compact_modified = row.locator("span.md\\:hidden")
    desktop_modified = row.locator("td.hidden.md\\:table-cell")
    expect(compact_modified).to_have_count(1)
    expect(desktop_modified).to_have_count(1)
    if compact:
        expect(compact_modified).to_be_visible()
        expect(desktop_modified).not_to_be_visible()
    else:
        expect(compact_modified).not_to_be_visible()
        expect(desktop_modified).to_be_visible()

    size_trigger = row.get_by_role("button", name="View size details for responsive-in-use.png")
    size_trigger.focus()
    expect(size_trigger).to_be_focused()
    if compact:
        size_trigger.press("Enter")
    else:
        size_trigger.click()
    expect(page.get_by_role("heading", name="Size details")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("heading", name="Size details")).not_to_be_visible()
    if compact:
        size_trigger.tap()
        expect(page.get_by_role("heading", name="Size details")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.get_by_role("heading", name="Size details")).not_to_be_visible()

    references_trigger = row.get_by_role("button", name="View chats using responsive-in-use.png")
    if compact:
        references_trigger.tap()
    else:
        references_trigger.click()
    references_dialog = page.get_by_role("dialog")
    expect(references_dialog).to_be_visible()
    expect(references_dialog).to_contain_text("This media item is not referenced by any chat.")
    references_dialog.get_by_role("button", name="Close").click()
    expect(references_dialog).not_to_be_visible()

    unused_row = page.locator("tbody tr").filter(has_text="responsive-unused.png")
    delete_button = unused_row.get_by_role("button", name="Delete")
    delete_button.focus()
    expect(delete_button).to_be_focused()
    if compact:
        delete_box = delete_button.bounding_box()
        assert delete_box is not None
        assert delete_box["width"] >= 44
        assert delete_box["height"] >= 44
        delete_button.tap()
    else:
        delete_button.click()
    delete_dialog = page.get_by_role("alertdialog")
    expect(delete_dialog).to_be_visible()
    delete_dialog.get_by_role("button", name="Cancel").click()
    expect(delete_dialog).not_to_be_visible()

    in_use_delete = row.get_by_role("button", name="Delete")
    expect(in_use_delete).to_be_disabled()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_media_surface_keeps_compact_touch_reachability(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    _install_media_fixture(page)
    login_as_user(page, frontend_url, test_user_credentials)

    for viewport_width, viewport_height in ((360, 667), (390, 844)):
        page.set_viewport_size({"width": viewport_width, "height": viewport_height})
        page.goto(f"{frontend_url}/media")
        page.wait_for_load_state("load")
        _assert_media_surface(page, compact=True)


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 1440, "height": 900})
def test_media_surface_keeps_desktop_detail_and_action_reachability(
    page: Page,
    frontend_url: str,
    test_user_credentials: dict[str, str],
) -> None:
    _install_media_fixture(page)
    login_as_user(page, frontend_url, test_user_credentials)
    page.goto(f"{frontend_url}/media")
    page.wait_for_load_state("load")
    _assert_media_surface(page, compact=False)
