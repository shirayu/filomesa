"""Browser acceptance for stable Virtua ownership during chat scrolling."""

from __future__ import annotations

from typing import TypeGuard

import pytest
from playwright.sync_api import CDPSession, ElementHandle, Locator, Page, expect

from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate

from .test_stream_backed_acceptance import create_saved_session, goto_saved_chat, send_message

TOP_TOLERANCE_PX = 8

pytestmark = pytest.mark.e2e_browser_oracle


def _seed_scrollable_history(page: Page, frontend_url: str, provider: E2EOpenAIProvider) -> None:
    seed_prompt = "t09 scroll continuity seed prompt"
    seed_answer = "\n".join(f"t09 scroll continuity line {index:03d}" for index in range(100))
    provider.set_script(seed_prompt, [seed_answer])
    send_message(page, seed_prompt)
    expect(page.get_by_text(seed_answer, exact=True)).to_be_visible(timeout=20_000)


def _scroll_metrics(owner: Locator) -> dict[str, float]:
    metrics = owner.evaluate(
        """element => ({
            scrollTop: element.scrollTop,
            scrollHeight: element.scrollHeight,
            clientHeight: element.clientHeight,
        })"""
    )
    assert _is_scroll_metrics(metrics)
    return metrics


def _is_scroll_metrics(value: object) -> TypeGuard[dict[str, float]]:
    return all(_is_numeric_metric(value, key) for key in ("scrollTop", "scrollHeight", "clientHeight"))


def _is_numeric_metric(value: object, key: str) -> bool:
    if not isinstance(value, dict):
        return False
    metric: object = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # Playwright evaluate returns an untyped mapping.
    return isinstance(metric, int | float)


def _send_cdp(cdp: CDPSession, method: str, params: dict[str, object]) -> None:
    cdp.send(method, params)  # pyright: ignore[reportUnknownMemberType]


def _wait_for_scrollable_owner(page: Page, owner: Locator) -> None:
    page.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollHeight > element.clientHeight;
        }""",
        timeout=20_000,
    )
    metrics = _scroll_metrics(owner)
    assert metrics["scrollHeight"] > metrics["clientHeight"]


def _move_to_bottom_with_wheel(page: Page, viewport: Locator) -> None:
    viewport.hover()
    for _ in range(80):
        page.mouse.wheel(0, 800)
    page.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollHeight - element.clientHeight - element.scrollTop <= 8;
        }""",
        timeout=20_000,
    )


def _assert_owner_is_connected(owner_handle: ElementHandle) -> None:
    assert owner_handle.evaluate("element => element.isConnected") is True


def _assert_at_top(owner: Locator) -> None:
    assert _scroll_metrics(owner)["scrollTop"] <= TOP_TOLERANCE_PX


@pytest.mark.e2e
def test_chat_scroll_owner_stays_stable_during_non_streaming_wheel(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A real wheel journey reaches the top without replacing the VList owner."""
    provider = configured_e2e_openai_provider
    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "t09 scroll continuity wheel")
    goto_saved_chat(page, frontend_url, session_id, provider)
    _seed_scrollable_history(page, frontend_url, provider)

    viewport = page.get_by_test_id("message-list-viewport")
    owner = page.get_by_test_id("message-list-scroll-owner")
    expect(viewport).to_be_visible(timeout=20_000)
    expect(owner).to_be_visible(timeout=20_000)
    _wait_for_scrollable_owner(page, owner)
    owner_handle = owner.element_handle()
    assert owner_handle is not None
    _move_to_bottom_with_wheel(page, viewport)
    metrics = _scroll_metrics(owner)
    assert metrics["scrollHeight"] - metrics["clientHeight"] - metrics["scrollTop"] <= TOP_TOLERANCE_PX

    viewport.hover()
    for _ in range(80):
        page.mouse.wheel(0, -800)
    page.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollTop <= 8;
        }""",
        timeout=20_000,
    )

    _assert_owner_is_connected(owner_handle)
    assert owner_handle.evaluate("element => element.isConnected") is True
    _assert_at_top(owner)
    expect(page.get_by_test_id("message-list-native-scroll")).to_have_count(0)


@pytest.mark.e2e
@pytest.mark.browser_context_args(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
def test_chat_scroll_owner_stays_stable_during_streaming_touch(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A real touch gesture stays on VList while a provider stream remains open."""
    provider = configured_e2e_openai_provider
    login_as_user(page, frontend_url, worker_test_user_credentials)
    session_id = create_saved_session(page, frontend_url, "t09 scroll continuity touch")
    goto_saved_chat(page, frontend_url, session_id, provider)
    _seed_scrollable_history(page, frontend_url, provider)

    stream_prompt = "t09 scroll continuity streaming prompt"
    stream_first = "t09 scroll continuity streaming first chunk"
    stream_tail = "t09 scroll continuity streaming tail"
    gate = ScriptGate()
    provider.set_script(stream_prompt, [stream_first, gate, stream_tail])

    viewport = page.get_by_test_id("message-list-viewport")
    owner = page.get_by_test_id("message-list-scroll-owner")
    expect(viewport).to_be_visible(timeout=20_000)
    _wait_for_scrollable_owner(page, owner)
    owner_handle = owner.element_handle()
    assert owner_handle is not None
    _move_to_bottom_with_wheel(page, viewport)
    send_message(page, stream_prompt)
    expect(page.get_by_text(stream_first, exact=True)).to_be_visible(timeout=20_000)
    expect(owner).to_be_visible(timeout=20_000)
    _move_to_bottom_with_wheel(page, viewport)
    metrics = _scroll_metrics(owner)
    assert metrics["scrollHeight"] - metrics["clientHeight"] - metrics["scrollTop"] <= TOP_TOLERANCE_PX

    box = owner.bounding_box()
    assert box is not None
    cdp = page.context.new_cdp_session(page)
    _send_cdp(cdp, "Emulation.setTouchEmulationEnabled", {"enabled": True, "configuration": "mobile"})
    x = box["x"] + box["width"] / 2
    start_y = box["y"] + min(100, box["height"] / 3)
    end_y = box["y"] + box["height"] - 20

    def touch_point(y: float) -> dict[str, float | int]:
        return {"x": x, "y": y, "radiusX": 1, "radiusY": 1, "force": 1, "id": 1}

    for _ in range(8):
        _send_cdp(cdp, "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [touch_point(start_y)]})
        for index in range(1, 8):
            _send_cdp(
                cdp,
                "Input.dispatchTouchEvent",
                {"type": "touchMove", "touchPoints": [touch_point(start_y + (end_y - start_y) * index / 7)]},
            )
        _send_cdp(cdp, "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollTop <= 8;
        }""",
        timeout=20_000,
    )

    _assert_owner_is_connected(owner_handle)
    assert owner_handle.evaluate("element => element.isConnected") is True
    _assert_at_top(owner)
    expect(page.get_by_test_id("message-list-native-scroll")).to_have_count(0)
    _send_cdp(cdp, "Emulation.setTouchEmulationEnabled", {"enabled": False})
    gate.release()
