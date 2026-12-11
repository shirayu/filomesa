"""Browser implementations for the five revision convergence manifest rows.

Each function integrates the resource lifecycle and diagnostic/no-effect oracle
with one manifest row from ``tests/e2e/fixtures/multi_tab_revision_convergence_scenarios.json``. The
row-consumption checker (``lint:tests:e2e-revision-convergence-scenarios``) inspects
only ``test_multi_tab_revision_convergence.test_revision_convergence_acceptance_scenarios``,
so splitting these implementations out to satisfy the line-count gate does not change
what that checker enforces; the thin ``test_*`` wrappers that call these functions stay
in the test module.
"""

from __future__ import annotations

from typing import Any

from playwright.sync_api import Browser, expect

from tests.e2e.auth_helpers import get_page_csrf_headers
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

from .helpers import (
    send_and_expect_persisted_stream,
    session_url_with_model,
    update_session_title_via_ui,
    wait_for_canonical_history_text,
)
from .revision_scenario_composer import (
    attempt_blocked_send_without_mutating_composer,
    seed_composer_draft_and_attachment,
)
from .revision_scenario_harness import (
    RevisionRequestBarrier,
    RevisionScenarioDiagnostics,
    assert_no_persisted_request,
    attempt_send_message_via_ui,
    begin_revision_scenario,
    current_revision,
    end_revision_scenario,
    prepare_scenario_reading_position,
    submit_title_via_ui,
)
from .revision_scenario_setup import assert_reading_position_preserved

DROP_GRAPH_HINT_SCRIPT = """
(() => {
  const NativeBroadcastChannel = window.BroadcastChannel;
  if (!NativeBroadcastChannel) return;
  class DropGraphHintChannel extends NativeBroadcastChannel {
    set onmessage(handler) {
      this._revisionHandler = handler;
      super.onmessage = handler
        ? (event) => {
            const mutation = event?.data?.payload?.mutation;
            if (mutation !== undefined && mutation !== "title-updated" && !window.__droppedGraphHint) {
              window.__droppedGraphHint = true;
              return;
            }
            handler(event);
          }
        : null;
    }

    get onmessage() {
      return this._revisionHandler ?? null;
    }
  }
  window.BroadcastChannel = DropGraphHintChannel;
})();
"""


def assert_event_immediate_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    diagnostics: RevisionScenarioDiagnostics,
    expected: dict[str, Any],
) -> None:
    """An immediate remote event closes the revision gate until recovery completes."""
    scenario_context = begin_revision_scenario(
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        "t08b2x3 immediate event",
        scenario_id="event-immediate-mutation",
        diagnostics=diagnostics,
    )
    diagnostics.attach_context(scenario_context)
    try:
        immediate_seed = "t08b2x3 immediate seed prompt"
        provider.set_script(immediate_seed, ["t08b2x3 immediate seed answer"])
        send_and_expect_persisted_stream(scenario_context.tab_a, immediate_seed)
        wait_for_canonical_history_text(
            scenario_context.tab_a, frontend_url, scenario_context.session_id, "t08b2x3 immediate seed answer"
        )
        scenario_context.tab_b.goto("about:blank")
        scenario_context.tab_b.goto(f"{frontend_url}/chat/{scenario_context.session_id}")
        expect(scenario_context.tab_b.get_by_test_id("message-list-viewport")).to_be_visible(timeout=20_000)

        draft = "t08b2x3 immediate retained draft"
        before_fingerprint = seed_composer_draft_and_attachment(scenario_context.tab_b, draft)

        barrier = RevisionRequestBarrier(
            scenario_context.tab_b, scenario_context.session_id, scenario_id="event-immediate-mutation"
        )
        diagnostics.attach_barrier(barrier)
        with barrier.install():
            barrier.arm()
            # A wait on tab_b's request event nested around update_session_title_via_ui's own inner
            # expect_response on tab_a (both waiting on the sync API's single dispatcher thread) can
            # starve the page.route handler for tab_b's runtime-history GET, leaving it unrouted and
            # never held; wait_for_held_route below proves the same "the GET arrived" fact by polling
            # the route handler's own bookkeeping instead of a second concurrent waiter on the
            # request event.
            update_session_title_via_ui(
                scenario_context.tab_a, scenario_context.session_id, "t08b2x3 immediate event updated"
            )
            barrier.wait_for_held_route(count=1)
            status = scenario_context.tab_b.get_by_test_id("chat-recovery-status")
            expect(status).to_be_visible(timeout=20_000)
            expect(status).to_have_attribute("role", expected["status_role"])
            expect(status).to_have_attribute("data-recovery-reason", expected["status_reason"])
            expect(status).to_have_attribute("data-recovery-phase", expected["status_phase"])
            expect(scenario_context.tab_b.get_by_test_id("remote-change-indicator")).not_to_be_attached(timeout=2_000)
            after_blocked = attempt_blocked_send_without_mutating_composer(
                scenario_context.tab_b,
                scenario_context.session_id,
                scenario_id="event-immediate-mutation",
            )
            assert after_blocked == before_fingerprint
            assert len(barrier.persisted_requests) == expected["persisted_request_count"], barrier.diagnostic()
            barrier.release_runtime_history()
            expect(status).not_to_be_attached(timeout=20_000)
    finally:
        end_revision_scenario(scenario_context)


def assert_pending_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    diagnostics: RevisionScenarioDiagnostics,
    expected: dict[str, Any],
) -> None:
    """A pending remote presentation closes the gate until the reading tab recovers."""
    scenario_context = begin_revision_scenario(
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        "t08b2x3 pending mutation",
        scenario_id="pending-mutation",
        diagnostics=diagnostics,
    )
    diagnostics.attach_context(scenario_context)
    try:
        prepare_scenario_reading_position(
            scenario_context,
            frontend_url,
            provider,
            "t08b2x3 pending seed prompt",
            " ".join(f"t08b2x3 pending seed line {index:03d}" for index in range(500)),
        )
        pending_prompt = "t08b2x3 pending mutation prompt"
        pending_answer = "t08b2x3 pending mutation answer"
        provider.set_script(pending_prompt, [pending_answer])

        barrier = RevisionRequestBarrier(
            scenario_context.tab_b, scenario_context.session_id, scenario_id="pending-mutation"
        )
        diagnostics.attach_barrier(barrier)
        with barrier.install():
            barrier.arm()
            send_and_expect_persisted_stream(scenario_context.tab_a, pending_prompt)
            barrier.wait_for_held_route(count=1)
            wait_for_canonical_history_text(
                scenario_context.tab_a, frontend_url, scenario_context.session_id, pending_answer
            )
            barrier.release_runtime_history()
            indicator = scenario_context.tab_b.get_by_test_id("remote-change-indicator")
            expect(indicator).to_be_visible(timeout=20_000)
            assert_reading_position_preserved(scenario_context)
            assert_no_persisted_request(
                scenario_context.tab_b,
                scenario_context.session_id,
                lambda: attempt_send_message_via_ui(scenario_context.tab_b, "t08b2x3 blocked pending"),
                scenario_id="pending-mutation",
            )
            assert len(barrier.persisted_requests) == expected["persisted_request_count"], barrier.diagnostic()
    finally:
        end_revision_scenario(scenario_context)


def assert_accepted_apply_mutation(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    diagnostics: RevisionScenarioDiagnostics,
    expected: dict[str, Any],
) -> None:
    """Accepting a pending remote apply reopens the gate with the accepted revision."""
    scenario_context = begin_revision_scenario(
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        "t08b2x3 accepted apply",
        scenario_id="accepted-apply-mutation",
        diagnostics=diagnostics,
    )
    diagnostics.attach_context(scenario_context)
    try:
        prepare_scenario_reading_position(
            scenario_context,
            frontend_url,
            provider,
            "t08b2x3 accepted seed prompt",
            " ".join(f"t08b2x3 accepted seed line {index:03d}" for index in range(500)),
        )
        accepted_prompt = "t08b2x3 accepted apply prompt"
        accepted_answer = "t08b2x3 accepted apply answer"
        provider.set_script(accepted_prompt, [accepted_answer])

        barrier = RevisionRequestBarrier(
            scenario_context.tab_b, scenario_context.session_id, scenario_id="accepted-apply-mutation"
        )
        diagnostics.attach_barrier(barrier)
        with barrier.install():
            barrier.arm()
            send_and_expect_persisted_stream(scenario_context.tab_a, accepted_prompt)
            barrier.wait_for_held_route(count=1)
            wait_for_canonical_history_text(
                scenario_context.tab_a, frontend_url, scenario_context.session_id, accepted_answer
            )
            barrier.release_runtime_history()
            indicator = scenario_context.tab_b.get_by_test_id("remote-change-indicator")
            expect(indicator).to_be_visible(timeout=20_000)
            indicator.get_by_role("button").click(timeout=5_000)
            expect(indicator).not_to_be_attached(timeout=20_000)
            accepted_revision = current_revision(scenario_context.tab_b, frontend_url, scenario_context.session_id)
            response = submit_title_via_ui(
                scenario_context.tab_b, scenario_context.session_id, "t08b2x3 accepted apply title"
            )
            assert response.status == 200
            assert len(barrier.persisted_requests) == expected["persisted_request_count"], barrier.diagnostic()
            assert barrier.persisted_requests[0]["expected_revision"] == accepted_revision
    finally:
        end_revision_scenario(scenario_context)


def assert_conflict_recovery_no_retry(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    diagnostics: RevisionScenarioDiagnostics,
    expected: dict[str, Any],
) -> None:
    """A 409 canonical conflict recovers without an automatic retry."""
    scenario_context = begin_revision_scenario(
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        "t08b2x3 conflict recovery",
        scenario_id="conflict-recovery-no-retry",
        diagnostics=diagnostics,
    )
    diagnostics.attach_context(scenario_context)
    try:
        barrier = RevisionRequestBarrier(
            scenario_context.tab_b, scenario_context.session_id, scenario_id="conflict-recovery-no-retry"
        )
        diagnostics.attach_barrier(barrier)
        with barrier.install():
            barrier.arm()
            external_update = scenario_context.tab_a.request.patch(
                f"{frontend_url}/api/sessions/{scenario_context.session_id}",
                headers=get_page_csrf_headers(scenario_context.tab_a),
                data={"title": "t08b2x3 external canonical title", "expected_revision": scenario_context.revision},
            )
            assert external_update.ok, external_update.text()
            # The response body carries the server-committed revision, while the barrier prevents
            # tab_b from applying that revision before its deliberately stale PATCH is sent.
            external_update_revision = external_update.json()["session"]["revision"]
            assert external_update_revision > scenario_context.revision

            # A nested outer expect_request around submit_title_via_ui's own inner expect_response
            # (both waiting on the sync API's single dispatcher thread) can starve the page.route
            # handler for the same GET, leaving it unrouted and never held; wait_for_held_route below
            # proves the same "the GET arrived" fact by polling the route handler's own bookkeeping
            # instead of a second concurrent waiter on the request event.
            first_response = submit_title_via_ui(
                scenario_context.tab_b, scenario_context.session_id, "t08b2x3 stale user title"
            )
            assert first_response.status == expected["first_status"]
            assert len(barrier.persisted_requests) == expected["first_request_count"], barrier.diagnostic()
            assert barrier.persisted_requests[0]["expected_revision"] == scenario_context.revision
            barrier.wait_for_held_route(count=1)
            barrier.release_runtime_history()
            # This session has no visible messages, so canonical recovery has no reading position to
            # protect and auto-applies even though it was triggered by this tab's own 409. The
            # recovered revision reopens the mutation gate without retrying the rejected request.
            assert expected["presentation_action"] == "auto-apply"
            indicator = scenario_context.tab_b.get_by_test_id("remote-change-indicator")
            expect(indicator).not_to_be_attached(timeout=20_000)
            expect(
                scenario_context.tab_b.get_by_text("t08b2x3 external canonical title", exact=True).first
            ).to_be_visible(timeout=20_000)
            assert len(barrier.persisted_requests) == expected["first_request_count"]
            second_revision = current_revision(scenario_context.tab_b, frontend_url, scenario_context.session_id)
            second_response = submit_title_via_ui(
                scenario_context.tab_b, scenario_context.session_id, "t08b2x3 retried after recovery"
            )
            assert second_response.status == expected["second_status"]
            assert len(barrier.persisted_requests) == expected["first_request_count"] + 1
            assert barrier.persisted_requests[-1]["expected_revision"] == second_revision
    finally:
        end_revision_scenario(scenario_context)


def assert_title_only_after_graph_hint_loss(
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    diagnostics: RevisionScenarioDiagnostics,
    expected: dict[str, Any],
) -> None:
    """Losing a graph-shaped hint still recovers through the title-only runtime-history diff."""
    graph_prompt = "t08b2x3 graph hint loss prompt"
    graph_answer = "t08b2x3 graph hint loss answer"
    provider.set_script(graph_prompt, [graph_answer])
    scenario_context = begin_revision_scenario(
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        "t08b2x3 graph hint loss",
        scenario_id="title-only-after-graph-hint-loss",
        drop_graph_hint_script=DROP_GRAPH_HINT_SCRIPT,
        diagnostics=diagnostics,
    )
    diagnostics.attach_context(scenario_context)
    try:
        # tab_b opens the session before any message exists (no seed to infer a model from, unlike
        # the other rows' tab_b, which navigates after a seed message already settled); the blocked
        # send below needs a selected model to reach the persisted-mutation gate check instead of
        # failing earlier for an unrelated reason. A direct ?model= navigation is cheaper than the
        # combobox-driven ensure_model_selected and still happens before the graph_prompt seed, so
        # it does not disturb the drop-hint script's live BroadcastChannel state (init scripts
        # reapply on every navigation).
        scenario_context.tab_b.goto(
            session_url_with_model(frontend_url, scenario_context.session_id, provider.wire_model_id)
        )
        expect(scenario_context.tab_b.get_by_test_id("message-list-viewport")).to_be_visible(timeout=20_000)
        send_and_expect_persisted_stream(scenario_context.tab_a, graph_prompt)
        expect(scenario_context.tab_a.get_by_text(graph_answer, exact=True)).to_be_visible(timeout=20_000)
        wait_for_canonical_history_text(scenario_context.tab_a, frontend_url, scenario_context.session_id, graph_answer)
        expect(scenario_context.tab_b.get_by_text(graph_answer, exact=True)).not_to_be_visible(timeout=2_000)

        barrier = RevisionRequestBarrier(
            scenario_context.tab_b, scenario_context.session_id, scenario_id="title-only-after-graph-hint-loss"
        )
        diagnostics.attach_barrier(barrier)
        with barrier.install():
            barrier.arm()
            # A wait on tab_b's request event nested around update_session_title_via_ui's own inner
            # expect_response on tab_a (both waiting on the sync API's single dispatcher thread) can
            # starve the page.route handler for tab_b's runtime-history GET, leaving it unrouted and
            # never held; wait_for_held_route below proves the same "the GET arrived" fact by polling
            # the route handler's own bookkeeping instead of a second concurrent waiter on the
            # request event.
            update_session_title_via_ui(
                scenario_context.tab_a, scenario_context.session_id, "t08b2x3 title after graph loss"
            )
            barrier.wait_for_held_route(count=1)
            blocked_send_text = "t08b2x3 title-only blocked"
            assert_no_persisted_request(
                scenario_context.tab_b,
                scenario_context.session_id,
                lambda: attempt_send_message_via_ui(scenario_context.tab_b, blocked_send_text),
                scenario_id="title-only-after-graph-hint-loss",
            )
            assert len(barrier.persisted_requests) == expected["persisted_request_count_before_recovery"], (
                barrier.diagnostic()
            )
            # The blocked draft remains in the composer until admission, but must not be added to
            # the visible message list; a regression that moved the gate check after addMessage
            # would still pass the zero-persisted-request assertion above.
            expect(
                scenario_context.tab_b.get_by_test_id("message-list-viewport").get_by_text(
                    blocked_send_text, exact=True
                )
            ).not_to_be_attached(timeout=2_000)
            barrier.release_runtime_history()
            # The recovered graph differs from what tab_b shows, but tab_b has never rendered a
            # message and therefore has no reading position to protect. Runtime-history recovery
            # auto-applies the graph and revision without exposing an unnecessary apply affordance.
            assert expected["presentation_action"] == "auto-apply"
            indicator = scenario_context.tab_b.get_by_test_id("remote-change-indicator")
            expect(indicator).not_to_be_attached(timeout=20_000)
            expect(scenario_context.tab_b.get_by_text(graph_answer, exact=True)).to_be_visible(timeout=20_000)
            recovered_revision = current_revision(scenario_context.tab_b, frontend_url, scenario_context.session_id)
            response = submit_title_via_ui(
                scenario_context.tab_b, scenario_context.session_id, "t08b2x3 title-only recovered"
            )
            assert response.status == 200
            assert len(barrier.persisted_requests) == expected["persisted_request_count_after_recovery"], (
                barrier.diagnostic()
            )
            assert barrier.persisted_requests[-1]["expected_revision"] == recovered_revision
    finally:
        end_revision_scenario(scenario_context)


__all__ = [
    "assert_accepted_apply_mutation",
    "assert_conflict_recovery_no_retry",
    "assert_event_immediate_mutation",
    "assert_pending_mutation",
    "assert_title_only_after_graph_hint_loss",
]
