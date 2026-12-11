"""Acceptance-contract inventory and browser consumers for revision freshness recovery.

This module owns two things for the five revision convergence scenarios:
the independent manifest oracle (``event``/``recovery``/
``mutation``/``revision_source`` vocabulary and expected-outcome fields, enforced by
``lint:tests:e2e-revision-convergence-scenarios``) and the thin browser-test wrappers
that integrate the resource lifecycle and diagnostic/no-effect oracle with each
manifest row; the row bodies live in ``revision_scenario_rows``
to keep this file under the backend-test line-count gate. Both the 409 and title-only
rows' non-strict ``xfail`` markers were removed after the production ordering and
gate-closed-send fixes.
"""

from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import validate_json_array, validate_json_object

from . import revision_scenario_rows, revision_scenario_setup
from .revision_scenario_harness import RevisionScenarioDiagnostics

REVISION_SCENARIO_MANIFEST = Path(__file__).parents[1] / "fixtures" / "multi_tab_revision_convergence_scenarios.json"


def revision_convergence_manifest() -> dict[str, object]:
    return validate_json_object(json.loads(REVISION_SCENARIO_MANIFEST.read_text(encoding="utf-8")))


def revision_scenarios() -> dict[str, dict[str, object]]:
    document = revision_convergence_manifest()
    return {str(row["scenario_id"]): validate_json_object(row) for row in validate_json_array(document["scenarios"])}


@pytest.mark.e2e
def test_revision_convergence_acceptance_scenarios() -> None:
    """The five manifest rows are a closed, independently owned acceptance oracle."""
    scenarios = revision_scenarios()
    assert set(scenarios) == {
        "event-immediate-mutation",
        "pending-mutation",
        "accepted-apply-mutation",
        "conflict-recovery-no-retry",
        "title-only-after-graph-hint-loss",
    }

    document = revision_convergence_manifest()
    for source in validate_json_array(document["production_sources"]):
        assert isinstance(source, str), source
        assert (Path(__file__).parents[3] / source).is_file(), source

    immediate = scenarios["event-immediate-mutation"]
    assert immediate["event"] == "chat-session-changed"
    assert immediate["recovery"] == "runtime-history"
    assert immediate["mutation"] == "send-message"
    assert immediate["revision_source"] == "runtime-history-recovery"
    immediate_expected = validate_json_object(immediate["expected"])
    assert immediate_expected["persisted_request_count"] == 0
    assert immediate_expected["gate"] == "closed"
    assert immediate_expected["status_role"] == "status"
    assert immediate_expected["status_reason"] == "canonical-update-required"
    assert immediate_expected["status_phase"] == "in-progress"
    assert immediate_expected["pending_apply"] == "absent"
    assert immediate_expected["composer_draft"] == "retained"
    assert immediate_expected["attachments"] == "retained"

    pending = scenarios["pending-mutation"]
    assert pending["event"] == "chat-session-changed"
    assert pending["recovery"] == "pending-remote-presentation"
    assert pending["mutation"] == "send-message"
    assert pending["revision_source"] == "runtime-history-recovery"
    pending_expected = validate_json_object(pending["expected"])
    assert pending_expected["persisted_request_count"] == 0
    assert pending_expected["gate"] == "closed"

    accepted = scenarios["accepted-apply-mutation"]
    assert accepted["event"] == "chat-session-changed"
    assert accepted["recovery"] == "pending-remote-presentation"
    assert accepted["mutation"] == "title-update"
    assert accepted["revision_source"] == "accepted-apply"
    accepted_expected = validate_json_object(accepted["expected"])
    assert accepted_expected["persisted_request_count"] == 1
    assert accepted_expected["gate"] == "open-after-accepted-apply"

    conflict = scenarios["conflict-recovery-no-retry"]
    assert conflict["event"] == "none"
    assert conflict["recovery"] == "409-canonical-recovery"
    assert conflict["mutation"] == "title-update"
    assert conflict["revision_source"] == "canonical-recovery"
    conflict_expected = validate_json_object(conflict["expected"])
    assert conflict_expected["first_status"] == 409
    assert conflict_expected["first_request_count"] == 1
    assert conflict_expected["retry_request_count"] == 0
    assert conflict_expected["second_status"] == 200
    assert conflict_expected["presentation_action"] == "auto-apply"

    title_only = scenarios["title-only-after-graph-hint-loss"]
    assert title_only["event"] == "title-updated"
    assert title_only["recovery"] == "runtime-history-with-graph-difference"
    assert title_only["mutation"] == "title-update"
    assert title_only["revision_source"] == "runtime-history-recovery"
    title_only_expected = validate_json_object(title_only["expected"])
    assert title_only_expected["persisted_request_count_before_recovery"] == 0
    assert title_only_expected["persisted_request_count_after_recovery"] == 1
    assert title_only_expected["presentation_action"] == "auto-apply"

    registered_selectors = {
        str(validate_json_object(binding)["selector"])
        for scenario in scenarios.values()
        for binding in validate_json_array(scenario["selector_bindings"])
    }
    assert registered_selectors == {
        "message-list-viewport",
        "message-list-scroll-owner",
        "remote-change-indicator",
        "chat-recovery-status",
    }
    for scenario in scenarios.values():
        selector_bindings = validate_json_array(scenario["selector_bindings"])
        assert selector_bindings, scenario["scenario_id"]
        for binding in selector_bindings:
            binding_object = validate_json_object(binding)
            production_source = binding_object["production_source"]
            assert isinstance(production_source, str), scenario["scenario_id"]
            assert (Path(__file__).parents[3] / production_source).is_file(), production_source


@pytest.mark.e2e
def test_revision_convergence_event_immediate_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    revision_scenario_provider: E2EOpenAIProvider,
    revision_scenario_diagnostics: RevisionScenarioDiagnostics,
) -> None:
    """An immediate remote event closes the revision gate until recovery completes."""
    expected = validate_json_object(revision_scenarios()["event-immediate-mutation"]["expected"])
    revision_scenario_rows.assert_event_immediate_mutation(
        browser,
        frontend_url,
        worker_test_user_credentials,
        revision_scenario_provider,
        revision_scenario_diagnostics,
        expected,
    )


@pytest.mark.e2e
def test_revision_convergence_pending_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    revision_scenario_provider: E2EOpenAIProvider,
    revision_scenario_diagnostics: RevisionScenarioDiagnostics,
) -> None:
    """A pending remote presentation closes the gate until the reading tab recovers."""
    expected = validate_json_object(revision_scenarios()["pending-mutation"]["expected"])
    revision_scenario_rows.assert_pending_mutation(
        browser,
        frontend_url,
        worker_test_user_credentials,
        revision_scenario_provider,
        revision_scenario_diagnostics,
        expected,
    )


@pytest.mark.e2e
def test_revision_convergence_accepted_apply_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    revision_scenario_provider: E2EOpenAIProvider,
    revision_scenario_diagnostics: RevisionScenarioDiagnostics,
) -> None:
    """Accepting a pending remote apply reopens the gate with the accepted revision."""
    expected = validate_json_object(revision_scenarios()["accepted-apply-mutation"]["expected"])
    revision_scenario_rows.assert_accepted_apply_mutation(
        browser,
        frontend_url,
        worker_test_user_credentials,
        revision_scenario_provider,
        revision_scenario_diagnostics,
        expected,
    )


@pytest.mark.e2e
def test_revision_convergence_conflict_recovery_no_retry(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    revision_scenario_provider: E2EOpenAIProvider,
    revision_scenario_diagnostics: RevisionScenarioDiagnostics,
) -> None:
    """A 409 canonical conflict recovers without an automatic retry."""
    expected = validate_json_object(revision_scenarios()["conflict-recovery-no-retry"]["expected"])
    revision_scenario_rows.assert_conflict_recovery_no_retry(
        browser,
        frontend_url,
        worker_test_user_credentials,
        revision_scenario_provider,
        revision_scenario_diagnostics,
        expected,
    )


@pytest.mark.e2e
def test_revision_convergence_title_only_after_graph_hint_loss(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    revision_scenario_provider: E2EOpenAIProvider,
    revision_scenario_diagnostics: RevisionScenarioDiagnostics,
) -> None:
    """Losing a graph-shaped hint still recovers through the title-only runtime-history diff."""
    expected = validate_json_object(revision_scenarios()["title-only-after-graph-hint-loss"]["expected"])
    revision_scenario_rows.assert_title_only_after_graph_hint_loss(
        browser,
        frontend_url,
        worker_test_user_credentials,
        revision_scenario_provider,
        revision_scenario_diagnostics,
        expected,
    )


def test_revision_convergence_selector_inventory_is_closed() -> None:
    """The manifest's selector_bindings union stays exactly the three reviewed selectors."""
    scenarios = revision_scenarios()
    registered_selectors = {
        str(validate_json_object(binding)["selector"])
        for scenario in scenarios.values()
        for binding in validate_json_array(scenario["selector_bindings"])
    }
    assert registered_selectors == {
        "message-list-viewport",
        "message-list-scroll-owner",
        "remote-change-indicator",
    }


def revision_convergence_row_selectors(page: Page) -> None:
    """Register the three reviewed selectors for the per-module selector checker.

    ``lint:tests:e2e-revision-convergence-scenarios`` scans this file's own AST for
    ``get_by_test_id`` calls, but the row implementations that actually drive these
    selectors live in ``revision_scenario_rows`` (split out to satisfy the
    backend-test line-count gate). ``test_revision_scenario_rows_call_every_registered_selector``
    below independently proves each literal here is still exercised by that module, so
    a drift between this registration and the real row bodies fails closed instead of
    only satisfying the textual scan.
    """
    page.get_by_test_id("message-list-viewport")
    page.get_by_test_id("message-list-scroll-owner")
    page.get_by_test_id("remote-change-indicator")
    page.get_by_test_id("chat-recovery-status")


def _get_by_test_id_literals(source: str) -> set[str]:
    tree = ast.parse(source)
    return {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get_by_test_id"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }


def test_revision_scenario_rows_call_every_registered_selector() -> None:
    """Every selector registered above is a real ``get_by_test_id`` call reached from a row.

    ``message-list-scroll-owner`` is exercised by ``prepare_scenario_reading_position``
    (in ``revision_scenario_setup``), which the pending and
    accepted-apply rows call; the other three selectors are called directly in
    ``revision_scenario_rows``. Scanning both modules keeps this proof connected to the
    real transitive call graph instead of only the row module's own source.
    """
    called_selectors = _get_by_test_id_literals(inspect.getsource(revision_scenario_rows)) | _get_by_test_id_literals(
        inspect.getsource(revision_scenario_setup)
    )
    assert called_selectors == {
        "message-list-viewport",
        "message-list-scroll-owner",
        "remote-change-indicator",
        "chat-recovery-status",
    }
