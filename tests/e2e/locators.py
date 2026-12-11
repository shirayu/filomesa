"""Fail-closed existence helpers for E2E scenarios.

These helpers make "the expected control must exist" the default outcome of
every existence check. Candidate locators are unioned with Playwright's
``or_()`` combinator and asserted through Playwright's auto-waiting assertion
contract, so a candidate that appears late still passes while a scenario
where none of the candidates ever match fails instead of falling through.

Candidates must be stable selectors registered by production components
(``data-testid`` based). Translated text, partial matches, and broad CSS
selectors are not acceptable candidates. Authorization-denial oracles are a
separate contract owned by the authorization negative-oracle work; see
``docs/cross-cutting/test.e2e.md`` for the ownership boundary.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from playwright.sync_api import Locator, Page, expect

DEFAULT_TIMEOUT_MS = 5000


def expect_any_attached(
    page: Page,
    locators: Sequence[Locator],
    *,
    what: str,
    timeout: float = DEFAULT_TIMEOUT_MS,
) -> Locator:
    """Assert that at least one candidate locator is attached and return the match.

    Fail-closed: when no candidate attaches within ``timeout`` the check raises
    ``AssertionError``; there is no fall-through path that passes the test.
    """
    combined = _combined_candidates(locators, what=what)
    try:
        expect(combined.first).to_be_attached(timeout=timeout)
    except AssertionError as exc:
        raise AssertionError(f"none of the expected locators for {what!r} were attached within {timeout} ms") from exc
    return combined.first


def expect_any_visible(
    page: Page,
    locators: Sequence[Locator],
    *,
    what: str,
    timeout: float = DEFAULT_TIMEOUT_MS,
) -> Locator:
    """Assert that at least one candidate locator is visible and return the match.

    Uses Playwright's auto-waiting visibility assertion rather than polling
    ``count()``: a candidate that becomes visible late within ``timeout`` still
    passes, and no candidate becoming visible fails the test.
    """
    combined = _combined_candidates(locators, what=what)
    try:
        expect(combined.first).to_be_visible(timeout=timeout)
    except AssertionError as exc:
        raise AssertionError(f"none of the expected locators for {what!r} were visible within {timeout} ms") from exc
    return combined.first


def expect_denied(
    page: Page,
    *,
    forbidden_url_part: str,
    forbidden_locators: Sequence[Locator],
    timeout: float = DEFAULT_TIMEOUT_MS,
) -> None:
    """Assert that a protected destination and its privileged UI are unavailable.

    The URL assertion proves that navigation did not remain in the protected
    area. Each supplied locator is asserted non-visible as an independent UI
    oracle, so a redirect alone cannot mask privileged content still rendered
    on the page.
    """
    try:
        expect(page).not_to_have_url(re.compile(re.escape(forbidden_url_part), re.IGNORECASE), timeout=timeout)
    except AssertionError as exc:
        raise AssertionError(
            f"denied navigation remained in the forbidden URL area {forbidden_url_part!r}: {page.url}"
        ) from exc
    for forbidden_locator in forbidden_locators:
        expect(forbidden_locator).not_to_be_visible(timeout=timeout)


def _combined_candidates(locators: Sequence[Locator], *, what: str) -> Locator:
    if not locators:
        raise AssertionError(f"no candidate locators were provided for {what!r}")
    combined = locators[0]
    for locator in locators[1:]:
        combined = combined.or_(locator)
    return combined
