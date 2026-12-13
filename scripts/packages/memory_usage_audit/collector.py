"""Playwright/CDP collector for browser memory audit evidence."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from playwright.sync_api import Browser, CDPSession, Page, Request

from .models import MemoryAuditReport, MemoryClassificationEvidence, MemorySample, classify_samples


class MemoryAuditCollector:
    """Collect page, CDP, and Chromium process observations at explicit checkpoints."""

    def __init__(
        self,
        page: Page,
        browser: Browser,
        *,
        scenario_id: str,
        capture_native_memory: bool = False,
    ) -> None:
        self._page = page
        self._browser = browser
        self._scenario_id = scenario_id
        self._capture_native_memory = capture_native_memory
        self._page_cdp: CDPSession | None = None
        self._browser_cdp: CDPSession | None = None
        self._native_sampling_enabled = False
        self._native_sampling_error: str | None = None
        self._active_streams: set[str] = set()
        self._samples: list[MemorySample] = []
        self._failures: list[str] = []
        self._attach_listeners()
        self._open_cdp_sessions()

    def _attach_listeners(self) -> None:
        self._page.on("console", self._record_console)
        self._page.on("pageerror", self._record_page_error)
        self._page.on("crash", self._record_page_crash)
        self._page.on("request", self._record_request)
        self._page.on("requestfinished", self._record_request_end)
        self._page.on("requestfailed", self._record_request_end)

    def _open_cdp_sessions(self) -> None:
        try:
            self._page_cdp = self._page.context.new_cdp_session(self._page)
            self._send_cdp(self._page_cdp, "Runtime.enable")
            if self._capture_native_memory:
                try:
                    self._send_cdp(
                        self._page_cdp,
                        "Memory.startSampling",
                        {"samplingInterval": 32_768, "suppressRandomness": True},
                    )
                    self._native_sampling_enabled = True
                except Exception as error:
                    self._native_sampling_error = f"Memory.startSampling failed: {error}"
        except Exception as error:
            self._failures.append(f"page CDP unavailable: {error}")
        try:
            self._browser_cdp = self._browser.new_browser_cdp_session()
        except Exception as error:
            self._failures.append(f"browser CDP unavailable: {error}")

    @staticmethod
    def _is_stream_request(request: Request) -> bool:
        return request.method == "POST" and "/api/chat/completions" in request.url

    def _record_request(self, request: Request) -> None:
        if self._is_stream_request(request):
            self._active_streams.add(request.url)

    def _record_request_end(self, request: Request) -> None:
        self._active_streams.discard(request.url)

    def _record_console(self, message: object) -> None:
        if getattr(message, "type", None) == "error":
            self._failures.append(f"browser console error: {getattr(message, 'text', message)}")

    def _record_page_error(self, error: BaseException) -> None:
        self._failures.append(f"browser page error: {error}")

    def _record_page_crash(self, _: Page) -> None:
        self._failures.append("browser page crashed")

    @staticmethod
    def _mapping(value: object) -> dict[str, object]:
        return cast(dict[str, object], value) if isinstance(value, dict) else {}

    @staticmethod
    def _send_cdp(session: CDPSession, method: str, params: dict[str, object] | None = None) -> object:
        return session.send(method, params)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType] - Playwright CDP response is validated below

    @staticmethod
    def _listen_cdp(session: CDPSession, event: str, handler: Callable[[object], None]) -> None:
        session.on(event, handler)  # pyright: ignore[reportUnknownMemberType] - Playwright stub types the event payload as untyped Dict; handlers validate it

    def _evaluate_page(self, expression: str) -> object:
        return self._page.evaluate(expression)  # pyright: ignore[reportUnknownMemberType] - page payload is validated below

    def _page_metrics(self) -> dict[str, object]:
        metrics = self._evaluate_page(
            """() => {
                const root = document.documentElement;
                const messages = [...document.querySelectorAll('[data-message-id]')];
                const rawBufferCount = root.getAttribute('data-memory-audit-stream-buffer-count');
                const readAuditMetric = (name) => {
                    const raw = root.getAttribute(name);
                    return raw === null ? null : Number(raw);
                };
                return {
                    temp_mode: new URL(window.location.href).searchParams.get('temp') === 'true',
                    message_dom_count: messages.length,
                    message_text_bytes: messages.reduce(
                        (total, element) => total + new TextEncoder().encode(element.textContent ?? '').byteLength,
                        0,
                    ),
                    stream_buffer_count: rawBufferCount === null ? null : Number(rawBufferCount),
                    chat_tree_message_count: readAuditMetric('data-memory-audit-chat-tree-message-count'),
                    chat_tree_text_bytes: readAuditMetric('data-memory-audit-chat-tree-text-bytes'),
                    visible_message_count: readAuditMetric('data-memory-audit-visible-message-count'),
                    visible_message_text_bytes: readAuditMetric('data-memory-audit-visible-message-text-bytes'),
                    stream_buffer_content_bytes: readAuditMetric('data-memory-audit-stream-buffer-content-bytes'),
                    stream_buffer_reasoning_bytes: readAuditMetric('data-memory-audit-stream-buffer-reasoning-bytes'),
                    performance_measure_count: performance.getEntriesByType('measure').length,
                    performance_mark_count: performance.getEntriesByType('mark').length,
                };
            }"""
        )
        return self._mapping(metrics)

    def _page_cdp_metrics(self) -> tuple[dict[str, object], dict[str, object], list[str]]:
        if self._page_cdp is None:
            return {}, {}, ["page CDP metrics unavailable"]
        errors: list[str] = []
        heap: dict[str, object] = {}
        dom: dict[str, object] = {}
        try:
            heap = self._mapping(self._send_cdp(self._page_cdp, "Runtime.getHeapUsage"))
        except Exception as error:
            errors.append(f"Runtime.getHeapUsage failed: {error}")
        try:
            dom = self._mapping(self._send_cdp(self._page_cdp, "Memory.getDOMCounters"))
        except Exception as error:
            errors.append(f"Memory.getDOMCounters failed: {error}")
        return heap, dom, errors

    def _process_memory(self) -> tuple[dict[str, int], dict[str, int], list[str]]:
        if self._browser_cdp is None:
            return {}, {}, ["browser process metrics unavailable"]
        try:
            payload = self._mapping(self._send_cdp(self._browser_cdp, "SystemInfo.getProcessInfo"))
        except Exception as error:
            return {}, {}, [f"SystemInfo.getProcessInfo failed: {error}"]
        process_info = payload.get("processInfo")
        if not isinstance(process_info, list):
            return {}, {}, ["SystemInfo.getProcessInfo returned no processInfo list"]
        memory_by_type: dict[str, int] = {}
        memory_by_process: dict[str, int] = {}
        for raw_entry in cast(list[object], process_info):
            entry = self._mapping(raw_entry)
            process_type = entry.get("type")
            process_id = entry.get("id")
            if isinstance(process_type, str) and isinstance(process_id, int):
                rss_bytes = self._read_process_rss(process_id)
                if rss_bytes is not None:
                    normalized_type = process_type.lower()
                    memory_by_type[normalized_type] = memory_by_type.get(normalized_type, 0) + rss_bytes
                    memory_by_process[f"{normalized_type}:{process_id}"] = rss_bytes
        return (
            memory_by_type,
            memory_by_process,
            [] if memory_by_type else ["Chromium process memory fields were unavailable"],
        )

    @staticmethod
    def _read_process_rss(process_id: int) -> int | None:
        """Read Linux RSS for the CDP-reported OS process without adding a dependency."""
        status_path = Path(f"/proc/{process_id}/status")
        try:
            lines = status_path.read_text(encoding="ascii").splitlines()
        except OSError:
            return None
        for line in lines:
            name, separator, value = line.partition(":")
            if name != "VmRSS" or separator == "":
                continue
            parts = value.strip().split()
            if len(parts) >= 2 and parts[1] == "kB" and parts[0].isdigit():
                return int(parts[0]) * 1024
        return None

    @staticmethod
    def _int_or_none(value: object) -> int | None:
        return value if isinstance(value, int) and value >= 0 else None

    def capture(self, label: str, *, collect_garbage: bool = False) -> MemorySample:
        """Capture one labeled checkpoint; unavailable metrics remain explicit nulls."""
        errors: list[str] = []
        if collect_garbage and self._page_cdp is not None:
            try:
                self._send_cdp(self._page_cdp, "HeapProfiler.collectGarbage")
            except Exception as error:
                errors.append(f"HeapProfiler.collectGarbage failed: {error}")
        page_metrics = self._page_metrics()
        heap, dom, cdp_errors = self._page_cdp_metrics()
        process_memory, process_memory_by_process, process_errors = self._process_memory()
        errors.extend(cdp_errors)
        errors.extend(process_errors)
        sample = MemorySample(
            label=label,
            captured_at=datetime.now(UTC),
            url=self._page.url,
            temp_mode=page_metrics.get("temp_mode") is True,
            js_heap_used_bytes=self._int_or_none(heap.get("usedSize")),
            js_heap_total_bytes=self._int_or_none(heap.get("totalSize")),
            js_embedder_heap_used_bytes=self._int_or_none(heap.get("embedderHeapUsedSize")),
            dom_documents=self._int_or_none(dom.get("documents")),
            dom_nodes=self._int_or_none(dom.get("nodes")),
            js_event_listeners=self._int_or_none(dom.get("jsEventListeners")),
            message_dom_count=self._int_or_none(page_metrics.get("message_dom_count")),
            message_text_bytes=self._int_or_none(page_metrics.get("message_text_bytes")),
            stream_buffer_count=self._int_or_none(page_metrics.get("stream_buffer_count")),
            chat_tree_message_count=self._int_or_none(page_metrics.get("chat_tree_message_count")),
            chat_tree_text_bytes=self._int_or_none(page_metrics.get("chat_tree_text_bytes")),
            visible_message_count=self._int_or_none(page_metrics.get("visible_message_count")),
            visible_message_text_bytes=self._int_or_none(page_metrics.get("visible_message_text_bytes")),
            stream_buffer_content_bytes=self._int_or_none(page_metrics.get("stream_buffer_content_bytes")),
            stream_buffer_reasoning_bytes=self._int_or_none(page_metrics.get("stream_buffer_reasoning_bytes")),
            performance_measure_count=self._int_or_none(page_metrics.get("performance_measure_count")),
            performance_mark_count=self._int_or_none(page_metrics.get("performance_mark_count")),
            active_stream_count=len(self._active_streams),
            process_memory_bytes=process_memory,
            process_memory_by_process_bytes=process_memory_by_process,
            observation_errors=tuple(errors),
        )
        self._samples.append(sample)
        return sample

    def save_heap_snapshot(self, output_path: Path) -> None:
        """Save a V8 heap snapshot for offline retainer analysis."""
        if self._page_cdp is None:
            raise RuntimeError("page CDP is unavailable")

        chunks: list[str] = []

        def record_chunk(params: object) -> None:
            chunk = self._mapping(params).get("chunk")
            if isinstance(chunk, str):
                chunks.append(chunk)

        self._listen_cdp(self._page_cdp, "HeapProfiler.addHeapSnapshotChunk", record_chunk)
        try:
            self._send_cdp(self._page_cdp, "HeapProfiler.enable")
            self._send_cdp(self._page_cdp, "HeapProfiler.takeHeapSnapshot", {"reportProgress": False})
        finally:
            self._page_cdp.remove_listener("HeapProfiler.addHeapSnapshotChunk", record_chunk)

        if not chunks:
            raise RuntimeError("HeapProfiler.takeHeapSnapshot returned no chunks")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("".join(chunks), encoding="utf-8")

    def save_native_memory_profile(self, output_path: Path) -> None:
        """Save the optional CDP native allocation sampling profile."""
        if self._native_sampling_error is not None:
            raise RuntimeError(self._native_sampling_error)
        if not self._native_sampling_enabled or self._page_cdp is None:
            raise RuntimeError("native memory sampling is not enabled")
        profile = self._send_cdp(self._page_cdp, "Memory.getSamplingProfile")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")

    def report(self, *, browser: dict[str, str]) -> MemoryAuditReport:
        """Build the portable evidence artifact without hiding measurement failures."""
        samples = tuple(self._samples)
        classifications: tuple[MemoryClassificationEvidence, ...] = classify_samples(samples)
        return MemoryAuditReport(
            schema_version=1,
            scenario_id=self._scenario_id,
            browser=browser,
            samples=samples,
            classifications=classifications,
            failures=tuple(self._failures),
        )

    def close(self) -> None:
        """Release event listeners and CDP sessions owned by this collector."""
        for event, handler in (
            ("console", self._record_console),
            ("pageerror", self._record_page_error),
            ("crash", self._record_page_crash),
            ("request", self._record_request),
            ("requestfinished", self._record_request_end),
            ("requestfailed", self._record_request_end),
        ):
            try:
                self._page.remove_listener(event, handler)
            except Exception as error:
                self._failures.append(f"failed to remove {event} listener: {error}")
        if self._page_cdp is not None:
            try:
                self._page_cdp.detach()
            except Exception as error:
                self._failures.append(f"failed to detach page CDP: {error}")
        if self._browser_cdp is not None:
            try:
                self._browser_cdp.detach()
            except Exception as error:
                self._failures.append(f"failed to detach browser CDP: {error}")
