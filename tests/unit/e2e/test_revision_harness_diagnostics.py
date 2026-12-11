"""Independent acceptance tests for revision harness diagnostics and no-effect behavior."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from tests.conftest import _classify_pytest_row_outcome
from tests.e2e.multi_tab.revision_scenario_harness import (
    RevisionRequestBarrier,
    RevisionRowOutcome,
    RevisionRowOutcomeLedger,
    RevisionScenarioDiagnostics,
    ScenarioFailurePhase,
    assert_no_persisted_request,
)


class _ObserverPage:
    def __init__(self, request_to_emit: object | None = None) -> None:
        self.listeners: list[object] = []
        self.request_to_emit = request_to_emit

    def on(self, event: str, listener: object) -> None:
        assert event == "request"
        self.listeners.append(listener)

    def remove_listener(self, event: str, listener: object) -> None:
        assert event == "request"
        self.listeners.remove(listener)

    def wait_for_event(self, event: str, predicate: object, timeout: int) -> object:
        assert event == "request"
        assert timeout > 0
        if self.request_to_emit is None:
            raise PlaywrightTimeoutError("observer timed out")
        assert predicate(self.request_to_emit)  # pyright: ignore[reportCallIssue]  # stub predicate exercises observer
        for listener in self.listeners:
            listener(self.request_to_emit)  # pyright: ignore[reportCallIssue]  # stub listener exercises observer
        return self.request_to_emit


NO_EFFECT_EXPECTATIONS = (
    ("action-timeout", "action-failed"),
    ("observer-timeout", "no-effect"),
    ("persisted-request", "request-detected"),
)

# Independent expected mapping from pytest report shape to row outcome, derived
# from pytest's own report semantics (not from the hook implementation):
# - xfail-skip: wasxfail=True, skipped=True -> xfailed
# - xpass-non-strict: wasxfail=True, passed=True (failed=False, skipped=False) -> no artifact
# - xpass-strict: wasxfail=None, failed=True -> failed
# - plain-failed: wasxfail=None, failed=True -> failed
REPORT_SHAPE_EXPECTATIONS = (
    ("xfail-skip", {"failed": False, "skipped": True, "wasxfail": True}, "xfailed"),
    ("xpass-non-strict", {"failed": False, "skipped": False, "wasxfail": True}, None),
    ("xpass-strict", {"failed": True, "skipped": False, "wasxfail": False}, "failed"),
    ("plain-failed", {"failed": True, "skipped": False, "wasxfail": False}, "failed"),
    ("plain-passed", {"failed": False, "skipped": False, "wasxfail": False}, None),
)


@pytest.mark.parametrize(
    ("case", "report_shape", "expected_outcome"),
    REPORT_SHAPE_EXPECTATIONS,
    ids=[case for case, _, _ in REPORT_SHAPE_EXPECTATIONS],
)
def test_pytest_row_outcome_classification_matches_independent_report_shape_table(
    case: str,
    report_shape: dict[str, bool],
    expected_outcome: str | None,
) -> None:
    del case
    assert _classify_pytest_row_outcome(**report_shape) == expected_outcome


@pytest.mark.parametrize(
    ("case", "expected"),
    NO_EFFECT_EXPECTATIONS,
)
def test_no_effect_oracle_matches_independent_expected_outcomes(case: str, expected: str) -> None:
    session_id = uuid4()
    request = SimpleNamespace(
        method="POST",
        url=f"http://frontend/api/sessions/{session_id}/messages",
        post_data_json={"message": "persisted"},
    )
    page = _ObserverPage(request if case == "persisted-request" else None)

    def action() -> None:
        if case == "action-timeout":
            raise PlaywrightTimeoutError("action timed out")

    if expected == "action-failed":
        with pytest.raises(PlaywrightTimeoutError, match="action timed out"):
            assert_no_persisted_request(page, session_id, action, scenario_id=case)  # pyright: ignore[reportArgumentType]  # stub page exercises observer
    elif expected == "no-effect":
        assert_no_persisted_request(page, session_id, action, scenario_id=case)  # pyright: ignore[reportArgumentType]  # stub page exercises observer
    else:
        with pytest.raises(AssertionError, match="persisted mutation request"):
            assert_no_persisted_request(page, session_id, action, scenario_id=case)  # pyright: ignore[reportArgumentType]  # stub page exercises observer


def test_failure_diagnostic_keeps_required_fields_for_each_failure_phase() -> None:
    page = _ObserverPage()
    diagnostics = RevisionScenarioDiagnostics("gw0::test_revision[scenario]")
    diagnostics.attach_scenario("pending-mutation")
    diagnostics.attach_provider(SimpleNamespace(diagnostic=lambda: "provider_state=running"))  # pyright: ignore[reportArgumentType]  # stub provider exercises diagnostics
    diagnostics.attach_barrier(RevisionRequestBarrier(page, uuid4(), scenario_id="pending-mutation"))  # pyright: ignore[reportArgumentType]  # stub page exercises diagnostics

    expected_fields = (
        "test_node=gw0::test_revision[scenario]",
        "scenario=pending-mutation",
        "provider_state=running",
        "barrier_phase=installed",
        "held_routes=0",
        "acquired_resources=none",
    )
    for phase in ScenarioFailurePhase:
        diagnostics.record_failure(phase, RevisionRowOutcome.FAILED)
        output = diagnostics.diagnostic()
        assert f"failure_phase={phase}" in output
        assert all(field in output for field in expected_fields)


def test_row_outcome_ledger_distinguishes_failed_xfailed_and_unexecuted() -> None:
    expected_rows = {
        "gw0::test_revision[event]": "event-immediate-mutation",
        "gw1::test_revision[pending]": "pending-mutation",
        "gw1::test_revision[accepted]": "accepted-apply-mutation",
    }
    ledger = RevisionRowOutcomeLedger(expected_rows)
    ledger.record("gw0::test_revision[event]", RevisionRowOutcome.FAILED)
    ledger.record("gw1::test_revision[pending]", RevisionRowOutcome.XFAILED)

    assert ledger.diagnostic() == (
        "row_outcomes="
        "gw0::test_revision[event]:event-immediate-mutation:failed,"
        "gw1::test_revision[accepted]:accepted-apply-mutation:not-executed,"
        "gw1::test_revision[pending]:pending-mutation:xfailed"
    )


def test_row_outcome_ledger_records_unregistered_row_instead_of_raising() -> None:
    """A row missing from the manifest must not crash the failure hook that records it."""
    ledger = RevisionRowOutcomeLedger({"gw0::test_revision[event]": "event-immediate-mutation"})

    ledger.record("gw2::test_revision[unwired]", RevisionRowOutcome.FAILED)

    assert ledger.diagnostic() == (
        "row_outcomes="
        "gw0::test_revision[event]:event-immediate-mutation:not-executed,"
        "gw2::test_revision[unwired]:unregistered:gw2::test_revision[unwired]:failed"
    )


def test_failure_artifact_embeds_shared_row_outcome_ledger() -> None:
    node_id = "gw0::test_revision[event]"
    ledger = RevisionRowOutcomeLedger({node_id: "event-immediate-mutation", "gw1::pending": "pending-mutation"})
    diagnostics = RevisionScenarioDiagnostics(node_id)
    diagnostics.attach_row_ledger(ledger)
    diagnostics.record_pytest_outcome("call", "failed")

    output = diagnostics.diagnostic()

    assert "row_outcomes=gw0::test_revision[event]:event-immediate-mutation:failed" in output
    assert "gw1::pending:pending-mutation:not-executed" in output
