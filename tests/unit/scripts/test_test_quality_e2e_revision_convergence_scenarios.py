"""Independent regression tests for the revision convergence acceptance-contract inventory."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.packages.test_quality.e2e_revision_convergence_scenarios import run_check

MANIFEST_PATH = Path("tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json")
CONSUMER_PATH = Path("tests/e2e/multi_tab/test_multi_tab_revision_convergence.py")
PRODUCTION_SOURCE = Path("frontend/src/features/chat/messages/display/MessageList/MessageListViewport.tsx")


def test_accepts_a_fully_connected_manifest(tmp_path: Path) -> None:
    _write_fixture(tmp_path)

    assert run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH) == []


def test_rejects_a_manifest_field_the_consumer_no_longer_asserts(tmp_path: Path) -> None:
    _write_fixture(tmp_path, first_manifest_recovery="pending-remote-presentation")

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any(
        "recovery value 'pending-remote-presentation' is not consumed" in violation.message for violation in violations
    )


def test_rejects_an_expected_value_the_consumer_no_longer_asserts(tmp_path: Path) -> None:
    _write_fixture(tmp_path, first_manifest_expected_count=1)

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any(
        "expected field 'persisted_request_count' value 1 is not consumed" in violation.message
        for violation in violations
    )


def test_a_field_value_shared_by_another_scenario_does_not_mask_the_mutation(tmp_path: Path) -> None:
    _write_fixture(tmp_path, second_manifest_recovery="runtime-history")

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any(
        "pending-mutation: recovery value 'runtime-history' is not consumed" in violation.message
        for violation in violations
    )


def test_rejects_a_missing_production_selector(tmp_path: Path) -> None:
    _write_fixture(tmp_path, production_selector=False)

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any(
        "production source is missing data-testid message-list-viewport" in violation.message
        for violation in violations
    )


def test_rejects_an_unregistered_consumer_selector(tmp_path: Path) -> None:
    _write_fixture(tmp_path, extra_consumer_selector=True)

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any(
        "consumer selector unregistered-thing is not registered" in violation.message for violation in violations
    )


def test_rejects_a_missing_production_source_file(tmp_path: Path) -> None:
    _write_fixture(tmp_path, missing_production_source=True)

    violations = run_check(tmp_path, MANIFEST_PATH, CONSUMER_PATH)

    assert any("production source does not exist" in violation.message for violation in violations)


def _write_fixture(
    root: Path,
    *,
    first_manifest_recovery: str = "runtime-history",
    first_manifest_expected_count: int = 0,
    second_manifest_recovery: str = "pending-remote-presentation",
    production_selector: bool = True,
    extra_consumer_selector: bool = False,
    missing_production_source: bool = False,
) -> None:
    production_path = root / PRODUCTION_SOURCE
    production_path.parent.mkdir(parents=True)
    production_path.write_text(
        '<div data-testid="message-list-viewport" />' if production_selector else "<div />",
        encoding="utf-8",
    )

    manifest_path = root / MANIFEST_PATH
    manifest_path.parent.mkdir(parents=True)
    production_sources = [
        "frontend/src/nonexistent.ts" if missing_production_source else str(PRODUCTION_SOURCE),
    ]
    manifest_path.write_text(
        json.dumps(
            {
                "version": 1,
                "production_sources": production_sources,
                "scenarios": [
                    {
                        "scenario_id": "event-immediate-mutation",
                        "event": "chat-session-changed",
                        "recovery": first_manifest_recovery,
                        "mutation": "send-message",
                        "revision_source": "runtime-history-recovery",
                        "expected": {"persisted_request_count": first_manifest_expected_count, "gate": "closed"},
                        "selector_bindings": [
                            {"selector": "message-list-viewport", "production_source": str(PRODUCTION_SOURCE)}
                        ],
                    },
                    {
                        "scenario_id": "pending-mutation",
                        "event": "chat-session-changed",
                        "recovery": second_manifest_recovery,
                        "mutation": "send-message",
                        "revision_source": "runtime-history-recovery",
                        "expected": {"persisted_request_count": 0, "gate": "closed"},
                        "selector_bindings": [
                            {"selector": "message-list-viewport", "production_source": str(PRODUCTION_SOURCE)}
                        ],
                    },
                    {
                        "scenario_id": "accepted-apply-mutation",
                        "event": "chat-session-changed",
                        "recovery": "pending-remote-presentation",
                        "mutation": "title-update",
                        "revision_source": "accepted-apply",
                        "expected": {"persisted_request_count": 1, "gate": "open-after-accepted-apply"},
                        "selector_bindings": [
                            {"selector": "message-list-viewport", "production_source": str(PRODUCTION_SOURCE)}
                        ],
                    },
                    {
                        "scenario_id": "conflict-recovery-no-retry",
                        "event": "none",
                        "recovery": "409-canonical-recovery",
                        "mutation": "title-update",
                        "revision_source": "canonical-recovery",
                        "expected": {"first_status": 409, "retry_request_count": 0},
                        "selector_bindings": [
                            {"selector": "message-list-viewport", "production_source": str(PRODUCTION_SOURCE)}
                        ],
                    },
                    {
                        "scenario_id": "title-only-after-graph-hint-loss",
                        "event": "title-updated",
                        "recovery": "runtime-history-with-graph-difference",
                        "mutation": "title-update",
                        "revision_source": "accepted-apply",
                        "expected": {"persisted_request_count_after_recovery": 1},
                        "selector_bindings": [
                            {"selector": "message-list-viewport", "production_source": str(PRODUCTION_SOURCE)}
                        ],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    consumer_path = root / CONSUMER_PATH
    consumer_path.parent.mkdir(parents=True)
    extra_selector_line = '    page.get_by_test_id("unregistered-thing")\n' if extra_consumer_selector else ""
    consumer_path.write_text(
        f"""def test_revision_convergence_acceptance_scenarios(page):
    first = scenarios["event-immediate-mutation"]
    assert first["event"] == "chat-session-changed"
    assert first["recovery"] == "runtime-history"
    assert first["mutation"] == "send-message"
    assert first["revision_source"] == "runtime-history-recovery"
    first_expected = first["expected"]
    assert first_expected["persisted_request_count"] == 0
    assert first_expected["gate"] == "closed"

    second = scenarios["pending-mutation"]
    assert second["event"] == "chat-session-changed"
    assert second["recovery"] == "pending-remote-presentation"
    assert second["mutation"] == "send-message"
    assert second["revision_source"] == "runtime-history-recovery"
    second_expected = second["expected"]
    assert second_expected["persisted_request_count"] == 0
    assert second_expected["gate"] == "closed"

    accepted = scenarios["accepted-apply-mutation"]
    assert accepted["event"] == "chat-session-changed"
    assert accepted["recovery"] == "pending-remote-presentation"
    assert accepted["mutation"] == "title-update"
    assert accepted["revision_source"] == "accepted-apply"
    accepted_expected = accepted["expected"]
    assert accepted_expected["persisted_request_count"] == 1
    assert accepted_expected["gate"] == "open-after-accepted-apply"

    conflict = scenarios["conflict-recovery-no-retry"]
    assert conflict["event"] == "none"
    assert conflict["recovery"] == "409-canonical-recovery"
    assert conflict["mutation"] == "title-update"
    assert conflict["revision_source"] == "canonical-recovery"
    conflict_expected = conflict["expected"]
    assert conflict_expected["first_status"] == 409
    assert conflict_expected["retry_request_count"] == 0

    title_only = scenarios["title-only-after-graph-hint-loss"]
    assert title_only["event"] == "title-updated"
    assert title_only["recovery"] == "runtime-history-with-graph-difference"
    assert title_only["mutation"] == "title-update"
    assert title_only["revision_source"] == "accepted-apply"
    title_only_expected = title_only["expected"]
    assert title_only_expected["persisted_request_count_after_recovery"] == 1

    page.get_by_test_id("message-list-viewport")
{extra_selector_line}""",
        encoding="utf-8",
    )
