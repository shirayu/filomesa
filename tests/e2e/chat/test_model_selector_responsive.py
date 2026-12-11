"""Responsive browser coverage for the chat model selector."""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import FloatRect, Locator, Page, Route, expect

from tests.e2e.auth_helpers import login_as_user

LONG_MODEL_ID = "fixture/long-selected-model"
LONG_MODEL_NAME = "A long selected model name for compact model selector verification"
LONG_MODEL_DISPLAY = f"{LONG_MODEL_NAME} ({LONG_MODEL_ID})"
KNOWN_MODEL_ID = "fixture/known-resource-model"
UNKNOWN_MODEL_ID = "fixture/unknown"
ANNOTATED_MODEL_ID = "fixture/annotated-model"


def _model(
    model_id: str,
    name: str,
    *,
    capabilities: dict[str, str] | None = None,
    estimated_vram_bytes: int | None = None,
    context_window_tokens: int | None = None,
) -> dict[str, object]:
    stem = model_id.replace("/", "-")
    return {
        "id": model_id,
        "name": name,
        "created": 0,
        "object": "model",
        "owned_by": "responsive-fixture",
        "provider": "responsive-fixture",
        "provider_name": "Responsive fixture",
        "model_family": "responsive",
        "canonical_model_key": f"mk1:{stem}:aaaaaaaa",
        "model_match_key": f"mm1:{stem}",
        "capabilities": capabilities or {},
        "supports_model_management": False,
        "estimated_vram_bytes": estimated_vram_bytes,
        "context_window_tokens": context_window_tokens,
    }


def _responsive_model_payload() -> dict[str, object]:
    return {
        "models": [
            _model(LONG_MODEL_ID, LONG_MODEL_NAME),
            _model(
                KNOWN_MODEL_ID,
                "Known resource model",
                capabilities={"image_input": "supported"},
                estimated_vram_bytes=8 * 1024 * 1024 * 1024,
                context_window_tokens=32_000,
            ),
            _model(UNKNOWN_MODEL_ID, "Unknown"),
            _model(ANNOTATED_MODEL_ID, "Annotated model", capabilities={"reasoning": "supported"}),
        ],
        "partial_errors": None,
    }


def _box(locator: Locator) -> FloatRect:
    box = locator.bounding_box()
    assert box is not None
    return box


def _assert_inside_viewport(page: Page, locator: Locator, viewport_width: int) -> None:
    box = _box(locator)
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= viewport_width


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 360, "height": 667}, is_mobile=True, has_touch=True)
def test_model_selector_is_readable_on_compact_touch_viewports(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Keep the mobile selector usable at both supported compact widths."""

    def fulfill_models(route: Route) -> None:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(_responsive_model_payload()))

    page.route("**/api/models", fulfill_models)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={LONG_MODEL_ID}")

    for viewport_width in (320, 360):
        page.set_viewport_size({"width": viewport_width, "height": 667})
        page.get_by_test_id("mobile-model-select-trigger").click()
        model_trigger = page.locator('[data-testid="model-select-trigger"]:visible')
        expect(model_trigger).to_be_visible()
        model_trigger.click()

        content = page.get_by_test_id("popover-content").last
        search_input = page.locator('[data-testid="model-select-filter-input"] input')
        controls = page.get_by_test_id("model-select-filter-controls")
        long_row = page.locator(f'[data-model-select-row="{LONG_MODEL_ID}"]')
        scroll_owner = page.get_by_test_id("model-select-scroll-owner")

        expect(search_input).to_be_visible()
        expect(controls).to_be_visible()
        expect(long_row).to_be_visible()
        expect(scroll_owner).to_be_visible()
        assert _box(search_input)["width"] >= viewport_width - 48
        assert _box(search_input)["height"] >= 44
        _assert_inside_viewport(page, content, viewport_width)
        _assert_inside_viewport(page, long_row, viewport_width)
        assert _box(content)["width"] <= viewport_width - 32
        assert page.evaluate("document.documentElement.scrollWidth") <= viewport_width

        before_focus = {
            name: _box(locator)
            for name, locator in (("search", search_input), ("controls", controls), ("row", long_row))
        }
        search_input.focus()
        after_focus = {
            name: _box(locator)
            for name, locator in (("search", search_input), ("controls", controls), ("row", long_row))
        }
        for name in before_focus:
            for coordinate in ("x", "y", "width", "height"):
                assert abs(after_focus[name][coordinate] - before_focus[name][coordinate]) <= 1

        for button in controls.get_by_role("button").all():
            assert _box(button)["height"] >= 44

        filter_trigger = controls.get_by_role("button", name="Filter options")
        filter_trigger.click()
        filter_content = page.locator("[data-radix-popper-content-wrapper]:visible").last
        expect(filter_content).to_be_visible()
        _assert_inside_viewport(page, filter_content, viewport_width)
        assert _box(filter_content)["width"] <= viewport_width - 32
        filter_close = page.get_by_role("button", name="Close").last
        expect(filter_close).to_be_visible()
        assert _box(filter_close)["height"] >= 44
        filter_close.click()

        sort_trigger = controls.get_by_role("button", name="Sort options")
        sort_trigger.click()
        sort_content = page.locator("[data-radix-popper-content-wrapper]:visible").last
        expect(sort_content).to_be_visible()
        _assert_inside_viewport(page, sort_content, viewport_width)
        assert _box(sort_content)["width"] <= viewport_width - 32
        sort_close = page.get_by_role("button", name="Close").last
        expect(sort_close).to_be_visible()
        assert _box(sort_close)["height"] >= 44
        sort_close.click()

        unknown_row = page.locator(f'[data-model-select-row="{UNKNOWN_MODEL_ID}"]')
        known_row = page.locator(f'[data-model-select-row="{KNOWN_MODEL_ID}"]')
        assert _box(unknown_row)["height"] <= 64
        assert _box(long_row)["height"] <= 96
        unknown_vram = unknown_row.get_by_role("img", name="VRAM size: VRAM size unknown")
        unknown_context = unknown_row.get_by_role("img", name="Context window: Context window unknown")
        expect(unknown_vram).to_be_attached()
        expect(unknown_context).to_be_attached()
        assert _box(unknown_vram)["width"] <= 1
        assert _box(unknown_vram)["height"] <= 1
        assert _box(unknown_context)["width"] <= 1
        assert _box(unknown_context)["height"] <= 1
        expect(known_row.get_by_role("img", name="Image Input: Supported")).to_be_visible()
        expect(known_row.get_by_role("img", name="VRAM size: 8 GiB")).to_be_visible()
        expect(known_row.get_by_role("img", name="Context window: 32K")).to_be_visible()
        expect(page.locator(f'[data-model-select-row="{LONG_MODEL_ID}"] > div').first).to_have_class(
            re.compile("bg-info")
        )
        expect(page.get_by_role("button", name="Model annotations").last).to_be_visible()
        expect(long_row.locator(f'[title="{LONG_MODEL_DISPLAY}"]')).to_be_visible()

        page.keyboard.press("Escape")
        expect(content).not_to_be_visible()
        page.get_by_test_id("mobile-model-select-trigger").click()


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 1024, "height": 768})
def test_model_selector_keeps_desktop_indicator_columns_aligned(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
) -> None:
    """Keep the capability and resource columns aligned on desktop.

    Use a worker-local account because model selection persists the default model
    and this test replaces the server model catalog with fixture-only models.
    """

    def fulfill_models(route: Route) -> None:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(_responsive_model_payload()))

    page.route("**/api/models", fulfill_models)
    login_as_user(page, frontend_url, worker_test_user_credentials)
    page.goto(f"{frontend_url}/chat?model={KNOWN_MODEL_ID}")
    page.get_by_test_id("model-select-trigger").click()

    rows = page.locator('[data-row-kind="model"]')
    capability_columns = [
        _box(rows.nth(index).get_by_test_id("model-capability-indicators"))["x"]
        for index in range(rows.count())
        if rows.nth(index).get_by_test_id("model-capability-indicators").count() > 0
    ]
    resource_columns = [
        _box(rows.nth(index).get_by_test_id("model-resource-indicators"))["x"]
        for index in range(rows.count())
        if rows.nth(index).get_by_test_id("model-resource-indicators").count() > 0
    ]
    assert len(capability_columns) >= 2
    assert len(resource_columns) >= 2
    assert max(capability_columns) - min(capability_columns) <= 1
    assert max(resource_columns) - min(resource_columns) <= 1
    assert page.evaluate("document.documentElement.scrollWidth") <= 1024
