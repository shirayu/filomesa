"""Unit coverage for memory audit contracts and classification signals."""

from datetime import UTC, datetime

import pytest

from scripts.packages.memory_usage_audit import MemoryClassification, MemorySample, classify_samples


def _sample(label: str, *, heap: int | None, messages: int, buffers: int | None, process: int = 100) -> MemorySample:
    return MemorySample(
        label=label,
        captured_at=datetime.now(UTC),
        url="http://localhost/chat",
        temp_mode=False,
        js_heap_used_bytes=heap,
        js_heap_total_bytes=heap,
        js_embedder_heap_used_bytes=heap,
        dom_documents=1,
        dom_nodes=messages * 10,
        js_event_listeners=messages,
        message_dom_count=messages,
        message_text_bytes=messages * 10,
        stream_buffer_count=buffers,
        active_stream_count=0,
        process_memory_bytes={"renderer": process},
    )


def test_classification_identifies_temporary_load_after_reset() -> None:
    samples = (
        _sample("baseline", heap=10, messages=0, buffers=0),
        _sample("turn-01-complete", heap=100, messages=2, buffers=0, process=120),
        _sample("after-reload", heap=20, messages=0, buffers=0, process=110),
    )

    result = classify_samples(samples)

    assert result[0].category is MemoryClassification.TEMPORARY_LOAD


def test_classification_identifies_history_retention_without_reset() -> None:
    samples = (
        _sample("baseline", heap=10, messages=0, buffers=0),
        _sample("turn-01-complete", heap=100, messages=2, buffers=0),
    )

    result = classify_samples(samples)

    assert result[0].category is MemoryClassification.INTENTIONAL_HISTORY


def test_classification_identifies_external_process_signal() -> None:
    samples = (
        _sample("baseline", heap=10, messages=0, buffers=0, process=100),
        _sample("turn-01-complete", heap=20, messages=1, buffers=0, process=100_000_000),
    )

    result = classify_samples(samples)

    assert result[-1].category is MemoryClassification.EXTERNAL_PROCESS


def test_classification_keeps_process_signal_unavailable_when_heap_is_missing() -> None:
    samples = (
        _sample("baseline", heap=None, messages=0, buffers=0, process=100),
        _sample("turn-01-complete", heap=None, messages=1, buffers=0, process=100_000_000),
    )

    result = classify_samples(samples)

    assert len(result) == 1
    assert result[0].category is MemoryClassification.MEASUREMENT_UNAVAILABLE


@pytest.mark.parametrize("reset_label", ("after-reload", "after-new-chat"))
def test_classification_rejects_missing_reset_heap_measurement(reset_label: str) -> None:
    samples = (
        _sample("baseline", heap=10, messages=0, buffers=0),
        _sample("turn-01-complete", heap=100, messages=2, buffers=0),
        _sample(reset_label, heap=None, messages=0, buffers=0),
    )

    result = classify_samples(samples)

    assert result[0].category is MemoryClassification.MEASUREMENT_UNAVAILABLE


def test_classification_rejects_missing_reset_state_measurement() -> None:
    samples = (
        _sample("baseline", heap=10, messages=0, buffers=0),
        _sample("turn-01-complete", heap=100, messages=2, buffers=0),
        _sample("after-new-chat", heap=20, messages=0, buffers=None),
    )

    result = classify_samples(samples)

    assert result[0].category is MemoryClassification.MEASUREMENT_UNAVAILABLE
