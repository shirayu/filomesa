"""Independent regression tests for E2E selector contract inventory checks."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.packages.test_quality.e2e_selector_contract_scenarios import run_check


def test_accepts_consumer_production_and_outcome_evidence(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=True, production_selector=True)

    assert run_check(tmp_path) == []


def test_rejects_a_missing_post_action_outcome(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=False, production_selector=True)

    violations = run_check(tmp_path)

    assert any("missing outcome source fragment" in violation.message for violation in violations)


def test_rejects_a_missing_browser_evidence_fragment(tmp_path: Path) -> None:
    _write_scenario(
        tmp_path,
        detached_outcome=True,
        production_selector=True,
        browser_evidence_fragment="response.request.method == 'POST'",
    )

    violations = run_check(tmp_path)

    assert any("missing browser evidence source fragment" in violation.message for violation in violations)


def test_rejects_a_missing_production_selector(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=True, production_selector=False)

    violations = run_check(tmp_path)

    assert any(
        "production source is missing data-testid chat-session-delete-button" in violation.message
        for violation in violations
    )


def test_selector_mutation_breaks_browser_outcome(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=True, production_selector=True)
    production_path = tmp_path / "frontend/src/features/chat/sessions/DeleteSessionButton.tsx"
    production_path.write_text(
        production_path.read_text(encoding="utf-8").replace(
            'data-testid="chat-session-delete-button"',
            'data-testid="renamed-delete-button"',
        ),
        encoding="utf-8",
    )

    violations = run_check(tmp_path)

    assert any(
        "production source is missing data-testid chat-session-delete-button" in violation.message
        for violation in violations
    )


def test_rejects_a_selector_literal_outside_the_test_id_attribute(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=True, production_selector=True, production_selector_decoy=True)

    violations = run_check(tmp_path)

    assert any(
        "production source is missing data-testid chat-session-delete-button" in violation.message
        for violation in violations
    )


def test_rejects_a_missing_consumer_selector(tmp_path: Path) -> None:
    _write_scenario(tmp_path, detached_outcome=True, production_selector=True, consumer_selector="other-control")

    violations = run_check(tmp_path)

    assert any("stable selector chat-session-delete-button is missing" in violation.message for violation in violations)


def _write_scenario(
    root: Path,
    *,
    detached_outcome: bool,
    production_selector: bool,
    production_selector_decoy: bool = False,
    consumer_selector: str = "chat-session-delete-button",
    browser_evidence_fragment: str = "response.request.method == 'DELETE'",
) -> None:
    test_path = root / "tests/e2e/chat/test_history.py"
    test_path.parent.mkdir(parents=True)
    outcome = "expect(row).not_to_be_attached()" if detached_outcome else "expect(row).to_be_attached()"
    test_path.write_text(
        f"""def test_deletion(page):
    row = page.get_by_test_id("chat-session-row")
    page.get_by_test_id("{consumer_selector}").click()
    page.get_by_test_id("intent-destructive")
    with page.expect_response(lambda response: response.request.method == "DELETE"):
        page.get_by_test_id("intent-alert-dialog-primary-action").click()
    {outcome}
""",
        encoding="utf-8",
    )
    production_path = root / "frontend/src/features/chat/sessions/DeleteSessionButton.tsx"
    production_path.parent.mkdir(parents=True)
    production_source = (
        """<div data-testid="chat-session-row" />
<Button data-testid="chat-session-delete-button" />
<div data-testid="intent-destructive" />
<Button data-testid="intent-alert-dialog-primary-action" />"""
        if production_selector
        else """<div data-testid="chat-session-row" />
<Button />
<div data-testid="intent-destructive" />
<Button data-testid="intent-alert-dialog-primary-action" />"""
    )
    if production_selector_decoy:
        production_source = production_source.replace(
            '<Button data-testid="chat-session-delete-button" />',
            '<Button data-testid="renamed-delete-button" title="chat-session-delete-button" />',
        )
    production_path.write_text(production_source, encoding="utf-8")
    manifest_path = root / "config/lint/e2e-selector-contract-scenarios.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(
        json.dumps(
            {
                "version": 1,
                "scenarios": [
                    {
                        "scenario_id": "chat-session-deletion",
                        "path": "tests/e2e/chat/test_history.py",
                        "test_function": "test_deletion",
                        "selector_bindings": [
                            {
                                "selector": "chat-session-row",
                                "production_source": "frontend/src/features/chat/sessions/DeleteSessionButton.tsx",
                            },
                            {
                                "selector": "chat-session-delete-button",
                                "production_source": "frontend/src/features/chat/sessions/DeleteSessionButton.tsx",
                            },
                            {
                                "selector": "intent-destructive",
                                "production_source": "frontend/src/features/chat/sessions/DeleteSessionButton.tsx",
                            },
                            {
                                "selector": "intent-alert-dialog-primary-action",
                                "production_source": "frontend/src/features/chat/sessions/DeleteSessionButton.tsx",
                            },
                        ],
                        "browser_evidence": "DELETE response",
                        "browser_evidence_source_fragments": [browser_evidence_fragment],
                        "outcome": "Session row is detached",
                        "outcome_source_fragments": ["not_to_be_attached"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
