"""Representative E2E tests for remote presentation across two tabs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_fresh_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import validate_json_object

from .helpers import (
    create_session,
    edit_and_submit_via_ui,
    ensure_model_selected,
    new_tab_from,
    prepare_page,
    send_and_expect_persisted_stream,
    session_url,
    session_url_with_model,
    wait_for_canonical_history_text,
)

REMOTE_PRESENTATION_SCENARIO_MANIFEST = (
    Path(__file__).parents[1] / "fixtures" / "multi_tab_remote_presentation_scenarios.json"
)


def _mark_remote_presentation_phase(phase: str) -> None:
    print(f"remote_presentation_phase={phase}", flush=True)


def remote_presentation_scenarios() -> dict[str, dict[str, object]]:
    document = validate_json_object(json.loads(REMOTE_PRESENTATION_SCENARIO_MANIFEST.read_text(encoding="utf-8")))
    scenarios = validate_json_object(document["scenarios"])
    return {key: validate_json_object(value) for key, value in scenarios.items()}


@pytest.mark.e2e
def test_remote_presentation_descendant_append_and_sibling_apply_across_tabs(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """A following tab auto-applies a descendant append but preserves its branch for a sibling."""
    scenarios = remote_presentation_scenarios()
    assert set(scenarios) == {
        "remote-presentation-descendant-append",
        "remote-presentation-sibling-pending-apply",
    }
    immediate = scenarios["remote-presentation-descendant-append"]
    pending = scenarios["remote-presentation-sibling-pending-apply"]
    assert immediate["outcome"] == "immediate-apply-no-indicator"
    assert immediate["graph_shape"] == "identity-preserving-descendant-append"
    assert immediate["scroll_state"] == "following"
    assert immediate["indicator"] == "absent"
    assert pending["outcome"] == "pending-with-apply-affordance"
    assert pending["graph_shape"] == "sibling-branch"
    assert pending["scroll_state"] == "following"
    assert pending["indicator"] == "present"
    assert pending["global_notice"] == "present-above-composer"
    assert pending["contextual_affordance"] == "target-message-header"
    assert pending["visible_branch"] == "preserved-before-apply"
    assert pending["apply"] == "explicit"

    provider = configured_e2e_openai_provider
    seed_prompt = "t07 remote presentation initial prompt"
    seed_answer = "t07 remote presentation initial answer"
    appended_prompt = "t07 remote presentation appended prompt"
    appended_answer = "t07 remote presentation appended answer"
    edited_prompt = "t07 remote presentation sibling prompt"
    edited_answer = "t07 remote presentation sibling answer"
    _mark_remote_presentation_phase("provider-setup")
    provider.set_script(seed_prompt, [seed_answer])
    provider.set_script(appended_prompt, [appended_answer])
    provider.set_script(edited_prompt, [edited_answer])

    _mark_remote_presentation_phase("tab-a-initialization")
    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(tab_a, provider.wire_model_id)
    session_id, _revision = create_session(tab_a, frontend_url, "t07 remote presentation")
    tab_a.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    ensure_model_selected(tab_a, provider.wire_model_id)

    send_and_expect_persisted_stream(tab_a, seed_prompt)
    expect(tab_a.get_by_text(seed_answer, exact=True)).to_be_visible(timeout=20_000)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, seed_answer)

    _mark_remote_presentation_phase("tab-b-initialization")
    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(tab_b.locator("textarea").last).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_test_id("message-list-viewport")).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_text(seed_answer, exact=True)).to_be_visible(timeout=20_000)

    _mark_remote_presentation_phase("append")
    send_and_expect_persisted_stream(tab_a, appended_prompt)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, appended_answer)
    expect(tab_b.get_by_text(appended_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_text(appended_answer, exact=True)).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_test_id("remote-change-indicator")).not_to_be_attached(timeout=5_000)
    expect(tab_b.get_by_test_id("remote-sibling-update")).not_to_be_attached(timeout=5_000)
    tab_b.locator("textarea").last.fill("remote presentation send probe")
    expect(tab_b.get_by_test_id("chat-send-button")).to_be_enabled(timeout=5_000)
    tab_b.locator("textarea").last.fill("")

    _mark_remote_presentation_phase("edit")
    tab_a.bring_to_front()
    edit_and_submit_via_ui(tab_a, appended_prompt, edited_prompt)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, edited_answer)

    tab_b.bring_to_front()
    indicator = tab_b.get_by_test_id("remote-change-indicator")
    expect(indicator).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_text(appended_prompt, exact=True)).to_be_visible(timeout=5_000)
    expect(tab_b.get_by_text(appended_answer, exact=True)).to_be_visible(timeout=5_000)
    expect(tab_b.get_by_text(edited_answer, exact=True)).not_to_be_visible(timeout=5_000)
    target_message = tab_b.locator("[data-message-id]", has=tab_b.get_by_text(appended_prompt, exact=True))
    contextual_update = target_message.get_by_test_id("remote-sibling-update")
    expect(contextual_update).to_be_visible(timeout=5_000)

    _mark_remote_presentation_phase("apply")
    contextual_update.click(timeout=5_000)
    expect(indicator).not_to_be_attached(timeout=20_000)
    expect(contextual_update).not_to_be_attached(timeout=20_000)
    expect(tab_b.get_by_text(edited_prompt, exact=True)).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_text(edited_answer, exact=True)).to_be_visible(timeout=20_000)
    expect(tab_b.get_by_text(appended_prompt, exact=True)).not_to_be_visible(timeout=5_000)
