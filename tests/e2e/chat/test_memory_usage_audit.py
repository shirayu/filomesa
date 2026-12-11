"""Opt-in E2E memory audit for long normal and temporary chats."""

from __future__ import annotations

import os
import platform
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect

from scripts.packages.memory_usage_audit import (
    MemoryAuditArtifact,
    MemoryAuditCollector,
    MemoryAuditFixture,
    MemoryAuditReport,
)
from tests.e2e.auth_helpers import login_as_user
from tests.e2e.openai_mock_provider import E2EOpenAIProvider

FIXTURE_PATH = Path(__file__).parents[1] / "fixtures" / "memory_usage_audit.json"
OUTPUT_ENV = "MEMORY_AUDIT_OUTPUT"
HEAP_SNAPSHOT_DIR_ENV = "MEMORY_AUDIT_HEAP_SNAPSHOT_DIR"
NATIVE_PROFILE_DIR_ENV = "MEMORY_AUDIT_NATIVE_PROFILE_DIR"
CLEAR_PERFORMANCE_ENTRIES_ENV = "MEMORY_AUDIT_CLEAR_PERFORMANCE_ENTRIES"
AUDIT_QUERY = "memory-audit=1"


def _load_fixture() -> MemoryAuditFixture:
    return MemoryAuditFixture.model_validate_json(FIXTURE_PATH.read_text(encoding="utf-8"))


def _goto_chat(page: Page, frontend_url: str, provider: E2EOpenAIProvider, *, temporary: bool) -> None:
    temporary_query = "&temp=true" if temporary else ""
    page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}{temporary_query}&{AUDIT_QUERY}")
    expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=15_000)


def _send_turn(page: Page, prompt: str, marker: str, collector: MemoryAuditCollector, label: str) -> None:
    composer = page.locator("textarea").last
    composer.fill(prompt)
    expect(composer).to_have_value(prompt, timeout=2_000)
    expect(page.get_by_test_id("chat-send-button")).to_be_enabled(timeout=2_000)
    page.get_by_test_id("chat-send-button").click()
    expect(composer).to_have_value("", timeout=10_000)
    expect(page.locator("html")).to_have_attribute("data-memory-audit-stream-buffer-count", "1", timeout=5_000)
    page.wait_for_function(
        """() => Number(document.documentElement.getAttribute('data-memory-audit-stream-buffer-content-bytes')) > 0
        || Number(document.documentElement.getAttribute('data-memory-audit-stream-buffer-reasoning-bytes')) > 0""",
        timeout=5_000,
    )
    _capture_required_checkpoint(collector, f"{label}-streaming")
    message_list = page.get_by_test_id("message-list-viewport")
    try:
        expect(message_list).to_contain_text(marker, timeout=10_000)
    except AssertionError as error:
        raise AssertionError(
            f"memory audit marker {marker!r} was not rendered; body={message_list.inner_text()}"
        ) from error
    expect(page.get_by_test_id("chat-send-button")).to_be_visible(timeout=10_000)


def _goto_with_audit_query(page: Page) -> None:
    separator = "&" if "?" in page.url else "?"
    page.goto(f"{page.url}{separator}{AUDIT_QUERY}")


def _clear_performance_entries(page: Page) -> None:
    page.evaluate("() => { performance.clearMeasures(); performance.clearMarks(); }")


def _capture_required_checkpoint(
    collector: MemoryAuditCollector,
    label: str,
    *,
    collect_garbage: bool = False,
    heap_snapshot_path: Path | None = None,
) -> None:
    sample = collector.capture(label, collect_garbage=collect_garbage)
    assert sample.js_heap_used_bytes is not None, f"{label}: JS heap measurement is unavailable"
    assert sample.stream_buffer_count is not None, f"{label}: stream buffer measurement is unavailable"
    if heap_snapshot_path is not None:
        collector.save_heap_snapshot(heap_snapshot_path)


def _run_chat(
    page: Page,
    browser: Browser,
    frontend_url: str,
    credentials: dict[str, str],
    provider: E2EOpenAIProvider,
    fixture: MemoryAuditFixture,
    *,
    temporary: bool,
) -> MemoryAuditReport:
    login_as_user(page, frontend_url, credentials)
    collector = MemoryAuditCollector(
        page,
        browser,
        scenario_id=f"{fixture.scenario_id}:{'temporary' if temporary else 'normal'}",
        capture_native_memory=os.environ.get(NATIVE_PROFILE_DIR_ENV) is not None,
    )
    try:
        _goto_chat(page, frontend_url, provider, temporary=temporary)
        _capture_required_checkpoint(collector, "baseline", collect_garbage=True)
        turns = fixture.turns * fixture.repeat_turns
        for turn_index, turn in enumerate(turns):
            provider.set_script(turn.prompt, list(turn.answer_chunks), delay_seconds=0.02)
            _send_turn(
                page, turn.prompt, turn.expected_answer_marker, collector, f"{turn.turn_id}-{turn_index + 1:02d}"
            )
            complete_label = f"{turn.turn_id}-{turn_index + 1:02d}-complete"
            snapshot_dir = os.environ.get(HEAP_SNAPSHOT_DIR_ENV)
            snapshot_path = (
                Path(snapshot_dir) / f"{'temporary' if temporary else 'normal'}-{complete_label}.heapsnapshot"
                if snapshot_dir and turn_index == len(turns) - 1
                else None
            )
            _capture_required_checkpoint(collector, complete_label, heap_snapshot_path=snapshot_path)
            if os.environ.get(CLEAR_PERFORMANCE_ENTRIES_ENV) == "1":
                _clear_performance_entries(page)

        if not temporary:
            _goto_with_audit_query(page)
            expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=15_000)
            _capture_required_checkpoint(collector, "after-reload", collect_garbage=True)
            page.get_by_role("link", name="New Chat", exact=True).click()
            expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=15_000)
            expect(page.locator("[data-message-id]")).to_have_count(0, timeout=10_000)
            snapshot_dir = os.environ.get(HEAP_SNAPSHOT_DIR_ENV)
            snapshot_path = Path(snapshot_dir) / "normal-after-new-chat.heapsnapshot" if snapshot_dir else None
            _capture_required_checkpoint(
                collector, "after-new-chat", collect_garbage=True, heap_snapshot_path=snapshot_path
            )
        else:
            page.goto(f"{frontend_url}/chat?model={provider.wire_model_id}&temp=true&{AUDIT_QUERY}")
            expect(page.get_by_test_id("model-select-trigger")).to_contain_text(provider.wire_model_id, timeout=15_000)
            expect(page.locator("[data-message-id]")).to_have_count(0, timeout=10_000)
            snapshot_dir = os.environ.get(HEAP_SNAPSHOT_DIR_ENV)
            snapshot_path = Path(snapshot_dir) / "temporary-after-new-chat.heapsnapshot" if snapshot_dir else None
            _capture_required_checkpoint(
                collector, "after-new-chat", collect_garbage=True, heap_snapshot_path=snapshot_path
            )

        native_profile_dir = os.environ.get(NATIVE_PROFILE_DIR_ENV)
        if native_profile_dir:
            profile_path = Path(native_profile_dir) / (
                f"{'temporary' if temporary else 'normal'}-final.native-memory.json"
            )
            collector.save_native_memory_profile(profile_path)

        return collector.report(
            browser={
                "browser_name": browser.browser_type.name,
                "browser_version": browser.version,
                "os": platform.platform(),
                "provider_model": provider.wire_model_id,
            }
        )
    finally:
        collector.close()


@pytest.mark.e2e
@pytest.mark.memory_audit
@pytest.mark.e2e_browser_oracle
@pytest.mark.timeout(180)
def test_long_chat_memory_audit(
    page: Page,
    browser: Browser,
    frontend_url: str,
    worker_test_user_credentials: dict[str, str],
    configured_e2e_openai_provider: E2EOpenAIProvider,
) -> None:
    """Record independent normal/temp chat checkpoints for later root-cause work."""
    fixture = _load_fixture()
    provider = configured_e2e_openai_provider
    normal_report = _run_chat(
        page,
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        fixture,
        temporary=False,
    )
    temporary_report = _run_chat(
        page,
        browser,
        frontend_url,
        worker_test_user_credentials,
        provider,
        fixture,
        temporary=True,
    )
    artifact = MemoryAuditArtifact(
        schema_version=1,
        fixture_scenario_id=fixture.scenario_id,
        browser=normal_report.browser,
        runs=(normal_report, temporary_report),
        failures=normal_report.failures + temporary_report.failures,
    )

    output_path = os.environ.get(OUTPUT_ENV)
    if output_path:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(artifact.model_dump_json(indent=2) + "\n", encoding="utf-8")

    assert artifact.failures == (), "; ".join(artifact.failures)
    observation_errors = [
        f"{run.scenario_id}:{sample.label}: {error}"
        for run in artifact.runs
        for sample in run.samples
        for error in sample.observation_errors
    ]
    assert observation_errors == [], "; ".join(observation_errors)
