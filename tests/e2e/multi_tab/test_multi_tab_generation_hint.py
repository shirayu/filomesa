"""Representative E2E tests for the lossy multi-tab generation hint."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.auth_helpers import login_fresh_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider, ScriptGate
from tests.factories import validate_json_array, validate_json_object

from .helpers import (
    create_session,
    ensure_model_selected,
    new_tab_from,
    prepare_page,
    send,
    session_url,
    session_url_with_model,
    wait_for_canonical_history_text,
)

GENERATION_HINT_SCENARIO_MANIFEST = Path(__file__).parents[1] / "fixtures" / "multi_tab_generation_hint_scenarios.json"
GENERATION_HINT_TERMINAL_ASSERTION_TIMEOUT_MS = 5_000


def generation_hint_scenarios() -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    document = validate_json_object(json.loads(GENERATION_HINT_SCENARIO_MANIFEST.read_text(encoding="utf-8")))
    scenarios = validate_json_object(document["scenarios"])
    return document, {key: validate_json_object(value) for key, value in scenarios.items()}


@pytest.mark.e2e
def test_generation_hint_started_and_matching_ended_clear_across_tabs(
    page: Page,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
    script_gate: ScriptGate,
) -> None:
    """A production generation episode shows in tab B and its matching terminal clears it."""
    document, scenarios = generation_hint_scenarios()
    assert set(scenarios) == {"generation-hint-started", "generation-hint-matching-ended"}

    focused_inventory = validate_json_object(document["focused_inventory"])
    inventory_path = focused_inventory["path"]
    inventory_test_path = focused_inventory["test_path"]
    assert isinstance(inventory_path, str)
    assert isinstance(inventory_test_path, str)
    repository_root = Path(__file__).parents[3]
    inventory_file = repository_root / inventory_path
    assert inventory_file.is_file()
    assert (repository_root / inventory_test_path).is_file()
    inventory = validate_json_object(json.loads(inventory_file.read_text(encoding="utf-8")))
    lifecycle_slugs: set[str] = set()
    for lifecycle_path in validate_json_array(inventory["lifecycle_paths"]):
        lifecycle_row = validate_json_object(lifecycle_path)
        slug = lifecycle_row["slug"]
        if isinstance(slug, str):
            lifecycle_slugs.add(slug)
    for required_slug in validate_json_array(focused_inventory["required_lifecycle_slugs"]):
        assert isinstance(required_slug, str)
        assert required_slug in lifecycle_slugs

    provider = configured_e2e_openai_provider
    prompt = "t07 generation hint prompt"
    answer = "t07 generation hint answer"
    provider.set_script(prompt, [answer, script_gate])

    tab_a = prepare_page(page)
    login_fresh_as_user(tab_a, frontend_url, worker_test_user_credentials)
    tab_a.goto(f"{frontend_url}/chat?model={provider.wire_model_id}")
    ensure_model_selected(tab_a, provider.wire_model_id)
    session_id, _revision = create_session(tab_a, frontend_url, "t07 generation hint")
    tab_a.goto(session_url_with_model(frontend_url, session_id, provider.wire_model_id))
    ensure_model_selected(tab_a, provider.wire_model_id)

    tab_b = new_tab_from(tab_a)
    tab_b.goto(session_url(frontend_url, session_id))
    expect(tab_b.locator("textarea").last).to_be_visible(timeout=20_000)
    generation_hint = tab_b.get_by_test_id("cross-tab-generation-hint")

    send(tab_a, prompt)
    expect(tab_a.get_by_text(answer, exact=True)).to_be_visible(timeout=20_000)
    expect(generation_hint).to_be_visible(timeout=20_000)

    script_gate.release()
    # The terminal assertion must resolve before the 20-second production expiry deadline.
    expect(generation_hint).not_to_be_attached(timeout=GENERATION_HINT_TERMINAL_ASSERTION_TIMEOUT_MS)
    wait_for_canonical_history_text(tab_a, frontend_url, session_id, answer)
