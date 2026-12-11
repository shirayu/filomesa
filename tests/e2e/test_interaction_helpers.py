"""Focused browser checks for bounded interaction-helper waits."""

from __future__ import annotations

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from tests.e2e.interaction_helpers import wait_for_opacity, wait_for_stable_top

pytestmark = pytest.mark.e2e_browser_oracle


@pytest.mark.e2e
def test_interaction_waits_are_bounded_and_accept_stable_conditions(page: Page) -> None:
    page.set_content('<div data-testid="target" style="opacity: 0.4; position: relative; top: 0px">target</div>')
    target = page.get_by_test_id("target")

    with pytest.raises(PlaywrightError, match="wait_for_opacity timed out after 100ms"):
        wait_for_opacity(target, "1", timeout_ms=100)

    page.evaluate(
        """() => {
            const target = document.querySelector('[data-testid="target"]');
            let offset = 0;
            const move = () => {
                offset = offset === 0 ? 2 : 0;
                target.style.top = `${offset}px`;
                requestAnimationFrame(move);
            };
            requestAnimationFrame(move);
        }"""
    )
    with pytest.raises(PlaywrightError, match="wait_for_stable_top timed out after 200ms"):
        wait_for_stable_top(target, timeout_ms=200)

    page.set_content('<div data-testid="vanishing" style="position: relative">target</div>')
    page.evaluate("setTimeout(() => document.querySelector('[data-testid=vanishing]').remove(), 100)")
    with pytest.raises(PlaywrightError, match="wait_for_stable_top target detached"):
        wait_for_stable_top(page.get_by_test_id("vanishing"), timeout_ms=2_000)

    page.set_content('<div data-testid="stable" style="position: relative; top: 0px">target</div>')
    stable = page.get_by_test_id("stable")
    wait_for_stable_top(stable, timeout_ms=5_000)
    wait_for_opacity(stable, "1", timeout_ms=5_000)
