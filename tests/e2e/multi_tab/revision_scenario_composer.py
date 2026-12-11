"""Composer retention helpers for revision convergence scenarios."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from filomesa.domain.value_objects.identifiers import SessionId

from .helpers import composer
from .revision_scenario_harness import assert_no_persisted_request


def seed_composer_draft_and_attachment(page: Page, draft: str) -> dict[str, object]:
    """Seed the production composer with a draft and one deterministic local attachment."""
    composer(page).fill(draft)
    expect(page.get_by_role("button", name="Add attachment")).to_be_enabled(timeout=10_000)
    page.locator("#file-attachment-input").set_input_files(
        {
            "name": "revision-recovery-retained.txt",
            "mimeType": "text/plain",
            "buffer": b"revision recovery attachment",
        }
    )
    expect(page.locator("[data-composer-attachment-index='0']")).to_be_visible(timeout=10_000)
    return capture_composer_input_fingerprint(page)


def capture_composer_input_fingerprint(page: Page) -> dict[str, object]:
    """Read the composer without changing its draft or attachment state."""
    attachment_items = page.locator("[data-composer-attachment-index]")
    names = [
        attachment_items.nth(index).locator("[title]").first.get_attribute("title")
        for index in range(attachment_items.count())
    ]
    return {
        "draft": composer(page).input_value(),
        "attachment_count": attachment_items.count(),
        "attachment_names": names,
    }


def attempt_blocked_send_without_mutating_composer(
    page: Page,
    session_id: SessionId,
    *,
    # lint: primitive-type-exempt - manifest row identity, not a domain identifier
    scenario_id: str,
) -> dict[str, object]:
    """Click the existing send control and prove the blocked attempt preserves the input."""
    before = capture_composer_input_fingerprint(page)
    assert_no_persisted_request(
        page,
        session_id,
        lambda: page.get_by_test_id("chat-send-button").click(timeout=5_000, force=True),
        scenario_id=scenario_id,
    )
    after = capture_composer_input_fingerprint(page)
    assert after == before, f"{scenario_id}: blocked send mutated composer: before={before} after={after}"
    return after


__all__ = [
    "attempt_blocked_send_without_mutating_composer",
    "capture_composer_input_fingerprint",
    "seed_composer_draft_and_attachment",
]
