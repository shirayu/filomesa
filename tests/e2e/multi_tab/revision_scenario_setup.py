"""Scenario-specific history seeding and reading-position setup."""

from __future__ import annotations

from typing import Protocol

from playwright.sync_api import Page, expect

from filomesa.domain.value_objects.identifiers import SessionId
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

from .helpers import send_and_expect_persisted_stream, session_url, wait_for_canonical_history_text

READING_OFFSET_TOLERANCE_PX = 8
BOTTOM_THRESHOLD_PX = 50


class ScenarioContext(Protocol):
    tab_a: Page
    tab_b: Page
    session_id: SessionId

    def diagnostic(self) -> str: ...  # pragma: no cover


def prepare_scenario_reading_position(
    context: ScenarioContext,
    frontend_url: str,
    provider: E2EOpenAIProvider,
    seed_prompt: str,
    seed_answer: str,
) -> None:
    """Seed a long history and move the second tab into a reading position."""
    tab_a, tab_b, session_id = context.tab_a, context.tab_b, context.session_id
    tab_b.goto("about:blank")
    provider.set_script(seed_prompt, [seed_answer])
    send_and_expect_persisted_stream(tab_a, seed_prompt)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, seed_answer)
    tab_b.goto(session_url(frontend_url, session_id))
    viewport = tab_b.get_by_test_id("message-list-viewport")
    expect(viewport).to_be_visible(timeout=20_000)
    viewport.hover()
    scroll_owner = tab_b.get_by_test_id("message-list-scroll-owner")
    expect(scroll_owner).to_be_attached(timeout=5_000)
    tab_b.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollHeight > element.clientHeight;
        }""",
        timeout=20_000,
    )
    for _ in range(80):
        tab_b.mouse.wheel(0, 800)
    tab_b.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollHeight - element.clientHeight - element.scrollTop <= 8;
        }""",
        timeout=20_000,
    )
    for _ in range(2):
        previous_scroll_top = scroll_owner.evaluate("element => element.scrollTop")
        tab_b.mouse.wheel(0, -800)
        tab_b.wait_for_function(
            """previous => {
                const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
                return element !== null
                    && element.scrollTop !== previous
                    && element.scrollHeight - element.clientHeight - element.scrollTop > 50;
            }""",
            arg=previous_scroll_top,
            timeout=20_000,
        )
    tab_b.wait_for_function(
        """() => {
            const element = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return element !== null && element.scrollTop > 0
                && element.scrollHeight - element.clientHeight - element.scrollTop > 50;
        }""",
        timeout=20_000,
    )
    scroll_offset = scroll_owner.evaluate(
        "element => element.scrollTop",
    )
    assert isinstance(scroll_offset, int | float) and scroll_offset > 0, context.diagnostic()
    tab_b.evaluate(
        """({ offset }) => {
            const owner = document.querySelector('[data-testid="message-list-scroll-owner"]');
            if (!(owner instanceof HTMLElement)) throw new Error("message list scroll owner is missing");
            window.__revisionReadingPosition = {
                owner,
                offset,
                bottomDistance: owner.scrollHeight - owner.clientHeight - owner.scrollTop,
            };
        }""",
        {"offset": scroll_offset},
    )


def wait_for_session_presentation_ready(page: Page) -> None:
    """Wait until the initial settled history has been applied to the visible session tree."""
    viewport = page.get_by_test_id("message-list-viewport")
    expect(viewport).to_be_visible(timeout=20_000)
    # ChatMessageListSection keeps the viewport mounted while the page-level presentation gate is
    # loading. Its loading PageState is the observable contract that the accepted apply has not yet
    # committed the session revision baton.
    expect(viewport.locator("xpath=..").get_by_role("status")).not_to_be_attached(timeout=20_000)


def assert_reading_position_preserved(context: ScenarioContext) -> None:
    """Prove remote recovery keeps the same owner and the paused reading offset."""
    context.tab_b.wait_for_function(
        """() => {
            const baseline = window.__revisionReadingPosition;
            const owner = document.querySelector('[data-testid="message-list-scroll-owner"]');
            return baseline !== undefined
                && owner instanceof HTMLElement
                && baseline.owner === owner
                && baseline.owner.isConnected
                && Math.abs(owner.scrollTop - baseline.offset) <= 8
                && owner.scrollHeight - owner.clientHeight - owner.scrollTop > 50;
        }""",
        timeout=20_000,
    )
    receipt = context.tab_b.evaluate(
        """() => {
            const baseline = window.__revisionReadingPosition;
            const owner = document.querySelector('[data-testid="message-list-scroll-owner"]');
            if (!baseline || !(owner instanceof HTMLElement)) return null;
            return {
                sameOwner: baseline.owner === owner,
                ownerConnected: baseline.owner.isConnected,
                offsetDelta: Math.abs(owner.scrollTop - baseline.offset),
                bottomDistance: owner.scrollHeight - owner.clientHeight - owner.scrollTop,
            };
        }"""
    )
    assert isinstance(receipt, dict) and receipt["sameOwner"] is True, f"{context.diagnostic()} receipt={receipt}"
    assert receipt["ownerConnected"] is True, f"{context.diagnostic()} receipt={receipt}"
    assert receipt["offsetDelta"] <= READING_OFFSET_TOLERANCE_PX, f"{context.diagnostic()} receipt={receipt}"
    assert receipt["bottomDistance"] > BOTTOM_THRESHOLD_PX, f"{context.diagnostic()} receipt={receipt}"


__all__ = [
    "assert_reading_position_preserved",
    "prepare_scenario_reading_position",
    "wait_for_session_presentation_ready",
]
