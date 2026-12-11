"""Unit tests for the fail-closed E2E existence helpers.

The real browser contract (auto-waiting against live DOM) is proven by the
migrated E2E scenarios and the documented browser mutation proof; these tests
pin the helper logic with stubs that deliberately expose no ``count()``
method: match returns the candidate union, no match fails closed, and the
Playwright waiting contract (timeout on the assertion, never count polling)
is preserved.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Locator, Page

from tests.e2e import locators as locators_module
from tests.e2e.locators import DEFAULT_TIMEOUT_MS, expect_any_attached, expect_any_visible, expect_denied


class StubAssertion:
    def __init__(self, calls: list[tuple[str, float | None]], *, matches: bool, page_url: str | None = None) -> None:
        self._calls = calls
        self._matches = matches
        self._page_url = page_url

    def to_be_attached(self, timeout: float | None = None) -> None:
        self._calls.append(("attached", timeout))
        if not self._matches:
            raise AssertionError("locator not attached (stub timeout expired)")

    def to_be_visible(self, timeout: float | None = None) -> None:
        self._calls.append(("visible", timeout))
        if not self._matches:
            raise AssertionError("locator not visible (stub timeout expired)")

    def not_to_be_visible(self, timeout: float | None = None) -> None:
        self._calls.append(("not-visible", timeout))
        if self._matches:
            raise AssertionError("locator was visible (stub authorization breach)")

    def not_to_have_url(self, pattern: re.Pattern[str], timeout: float | None = None) -> None:
        self._calls.append(("not-url", timeout))
        if self._page_url is not None and pattern.search(self._page_url):
            raise AssertionError("page remained in the forbidden URL area")


class StubLocator:
    """Minimal Locator stand-in unioned via ``or_`` like the Playwright API.

    ``count`` exists only to prove the helpers never fall back to polling it;
    any call fails the test.
    """

    def __init__(self, name: str, parts: tuple[str, ...] | None = None) -> None:
        self.name = name
        self.parts = parts or (name,)

    def or_(self, other: StubLocator) -> StubLocator:
        return StubLocator(f"{self.name}|{other.name}", self.parts + other.parts)

    @property
    def first(self) -> StubLocator:
        return self

    def count(self) -> int:
        raise AssertionError("existence helpers must use the Playwright waiting contract, not count() polling")


class StubPage:
    def __init__(self, url: str) -> None:
        self.url = url


def _install_expect(monkeypatch: pytest.MonkeyPatch, *, matches: bool) -> list[tuple[str, float | None]]:
    calls: list[tuple[str, float | None]] = []

    def fake_expect(target: object) -> StubAssertion:
        assert isinstance(target, (StubLocator, StubPage))
        page_url = target.url if isinstance(target, StubPage) else None
        return StubAssertion(calls, matches=matches, page_url=page_url)

    monkeypatch.setattr(locators_module, "expect", fake_expect)
    return calls


def _page(url: str = "http://example.test/login") -> Page:
    return StubPage(url)  # pyright: ignore[reportReturnType] - deliberate browser page stub


def _locator(name: str) -> Locator:
    return StubLocator(name)  # pyright: ignore[reportReturnType] - deliberate browser locator stub


def test_attached_match_returns_the_candidate_and_uses_the_default_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_expect(monkeypatch, matches=True)

    result = expect_any_attached(_page(), [_locator("create-button")], what="create button")

    assert isinstance(result, StubLocator)
    assert result.parts == ("create-button",)
    assert calls == [("attached", DEFAULT_TIMEOUT_MS)]


def test_attached_match_unions_candidates_with_or(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=True)

    result = expect_any_attached(
        _page(),
        [_locator("api-keys-table"), _locator("api-keys-empty-state")],
        what="table or empty state",
    )

    assert isinstance(result, StubLocator)
    assert result.parts == ("api-keys-table", "api-keys-empty-state")


def test_attached_no_match_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=False)

    with pytest.raises(AssertionError, match=r"none of the expected locators for 'create button' were attached"):
        expect_any_attached(_page(), [_locator("create-button")], what="create button")


def test_visible_no_match_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=False)

    with pytest.raises(AssertionError, match=r"none of the expected locators for 'name input' were visible"):
        expect_any_visible(_page(), [_locator("name-input")], what="name input")


def test_visible_match_passes_a_custom_timeout_to_the_assertion(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_expect(monkeypatch, matches=True)

    expect_any_visible(_page(), [_locator("copy-button")], what="copy button", timeout=250)

    assert calls == [("visible", 250)]


def test_late_match_within_the_waiting_contract_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A candidate that matches when the assertion waits succeeds (matches=True stands in for a late attach)."""
    calls = _install_expect(monkeypatch, matches=True)

    result = expect_any_attached(_page(), [_locator("late-control")], what="late control")

    assert isinstance(result, StubLocator)
    assert calls == [("attached", DEFAULT_TIMEOUT_MS)]


def test_empty_candidates_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=True)

    with pytest.raises(AssertionError, match=r"no candidate locators were provided for 'nothing'"):
        expect_any_attached(_page(), [], what="nothing")


def test_denied_destination_requires_a_non_forbidden_url_and_hidden_privileged_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _install_expect(monkeypatch, matches=False)

    expect_denied(
        _page(),
        forbidden_url_part="admin",
        forbidden_locators=[_locator("users-table")],
    )

    assert calls == [("not-url", DEFAULT_TIMEOUT_MS), ("not-visible", DEFAULT_TIMEOUT_MS)]


def test_denied_destination_fails_when_navigation_stays_in_the_protected_area(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=False)

    with pytest.raises(AssertionError, match="forbidden URL area 'admin'"):
        expect_denied(
            _page("http://example.test/admin/users"),
            forbidden_url_part="admin",
            forbidden_locators=[_locator("users-table")],
        )


def test_denied_destination_fails_when_privileged_content_is_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_expect(monkeypatch, matches=True)

    with pytest.raises(AssertionError, match="authorization breach"):
        expect_denied(
            _page(),
            forbidden_url_part="admin",
            forbidden_locators=[_locator("users-table")],
        )
