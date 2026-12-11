"""Independent contracts for the memory audit fixture and collected evidence."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MemoryAuditTurn(BaseModel):
    """One fixed prompt and its independently authored streamed answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    turn_id: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    answer_chunks: tuple[str, ...] = Field(min_length=1)
    expected_answer: str = Field(min_length=1)
    expected_answer_marker: str = Field(min_length=1)

    @model_validator(mode="after")
    def answer_chunks_match_oracle(self) -> MemoryAuditTurn:
        if "".join(self.answer_chunks) != self.expected_answer:
            raise ValueError("answer_chunks must match the independently authored expected_answer")
        if self.expected_answer_marker not in self.expected_answer:
            raise ValueError("expected_answer_marker must occur in expected_answer")
        return self


class MemoryAuditFixture(BaseModel):
    """The versioned, hand-authored input and output oracle for a run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(ge=1)
    scenario_id: str = Field(min_length=1)
    repeat_turns: int = Field(default=1, ge=1)
    turns: tuple[MemoryAuditTurn, ...] = Field(min_length=1)


class MemoryClassification(StrEnum):
    """Evidence buckets used by the diagnostic report."""

    TEMPORARY_LOAD = "temporary_load"
    INTENTIONAL_HISTORY = "intentional_history"
    RETAINED_REFERENCE = "retained_reference_candidate"
    EXTERNAL_PROCESS = "external_process_candidate"
    MEASUREMENT_UNAVAILABLE = "measurement_unavailable"


class MemoryClassificationEvidence(BaseModel):
    """A classification with the samples that support it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: MemoryClassification
    evidence: str = Field(min_length=1)
    sample_labels: tuple[str, ...]


class MemorySample(BaseModel):
    """One point-in-time browser and process observation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str = Field(min_length=1)
    captured_at: datetime
    url: str = Field(min_length=1)
    temp_mode: bool
    js_heap_used_bytes: int | None = Field(default=None, ge=0)
    js_heap_total_bytes: int | None = Field(default=None, ge=0)
    js_embedder_heap_used_bytes: int | None = Field(default=None, ge=0)
    dom_documents: int | None = Field(default=None, ge=0)
    dom_nodes: int | None = Field(default=None, ge=0)
    js_event_listeners: int | None = Field(default=None, ge=0)
    message_dom_count: int | None = Field(default=None, ge=0)
    message_text_bytes: int | None = Field(default=None, ge=0)
    stream_buffer_count: int | None = Field(default=None, ge=0)
    chat_tree_message_count: int | None = Field(default=None, ge=0)
    chat_tree_text_bytes: int | None = Field(default=None, ge=0)
    visible_message_count: int | None = Field(default=None, ge=0)
    visible_message_text_bytes: int | None = Field(default=None, ge=0)
    stream_buffer_content_bytes: int | None = Field(default=None, ge=0)
    stream_buffer_reasoning_bytes: int | None = Field(default=None, ge=0)
    performance_measure_count: int | None = Field(default=None, ge=0)
    performance_mark_count: int | None = Field(default=None, ge=0)
    active_stream_count: int = Field(ge=0)
    process_memory_bytes: dict[str, int] = Field(default_factory=dict)
    process_memory_by_process_bytes: dict[str, int] = Field(default_factory=dict)
    observation_errors: tuple[str, ...] = ()


class MemoryAuditReport(BaseModel):
    """Portable JSON artifact for a single diagnostic run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(ge=1)
    scenario_id: str = Field(min_length=1)
    browser: dict[str, str]
    samples: tuple[MemorySample, ...] = Field(min_length=1)
    classifications: tuple[MemoryClassificationEvidence, ...]
    failures: tuple[str, ...] = ()


class MemoryAuditArtifact(BaseModel):
    """Combined comparison artifact for normal and temporary chat runs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(ge=1)
    fixture_scenario_id: str = Field(min_length=1)
    browser: dict[str, str]
    runs: tuple[MemoryAuditReport, ...] = Field(min_length=1)
    failures: tuple[str, ...] = ()


_RESET_LABELS = frozenset({"after-new-chat", "after-reload"})
_MIN_RETAINED_BYTES = 16 * 1024 * 1024


def _sample_by_label(samples: tuple[MemorySample, ...], label: str) -> MemorySample | None:
    return next((sample for sample in reversed(samples) if sample.label == label), None)


def _classify_heap_and_dom(samples: tuple[MemorySample, ...]) -> MemoryClassificationEvidence:
    baseline = _sample_by_label(samples, "baseline")
    reset_samples = tuple(sample for sample in samples if sample.label in _RESET_LABELS)
    peak = max(
        (sample for sample in samples if sample.js_heap_used_bytes is not None),
        key=lambda item: item.js_heap_used_bytes or 0,
        default=None,
    )
    if baseline is None or peak is None or baseline.js_heap_used_bytes is None or peak.js_heap_used_bytes is None:
        return MemoryClassificationEvidence(
            category=MemoryClassification.MEASUREMENT_UNAVAILABLE,
            evidence="baseline or JS heap data is unavailable",
            sample_labels=tuple(sample.label for sample in samples),
        )

    latest_reset = reset_samples[-1] if reset_samples else None
    if latest_reset is not None:
        reset_measurements = (
            latest_reset.js_heap_used_bytes,
            latest_reset.message_dom_count,
            latest_reset.stream_buffer_count,
        )
        if any(measurement is None for measurement in reset_measurements):
            return MemoryClassificationEvidence(
                category=MemoryClassification.MEASUREMENT_UNAVAILABLE,
                evidence="reset/reload state or JS heap data is unavailable",
                sample_labels=(baseline.label, latest_reset.label),
            )

        assert latest_reset.js_heap_used_bytes is not None
        retained_bytes = latest_reset.js_heap_used_bytes - baseline.js_heap_used_bytes
        messages_cleared = latest_reset.message_dom_count == 0 and latest_reset.stream_buffer_count == 0
        if messages_cleared and retained_bytes > _MIN_RETAINED_BYTES:
            return MemoryClassificationEvidence(
                category=MemoryClassification.RETAINED_REFERENCE,
                evidence=f"reset/reload cleared visible state but retained {retained_bytes} JS heap bytes",
                sample_labels=(baseline.label, peak.label, latest_reset.label),
            )
        if latest_reset.js_heap_used_bytes < peak.js_heap_used_bytes:
            return MemoryClassificationEvidence(
                category=MemoryClassification.TEMPORARY_LOAD,
                evidence=(
                    f"reset/reload reduced JS heap by {peak.js_heap_used_bytes - latest_reset.js_heap_used_bytes} bytes"
                ),
                sample_labels=(peak.label, latest_reset.label),
            )

    if (
        peak.message_dom_count is not None
        and peak.message_dom_count > 0
        and peak.js_heap_used_bytes > baseline.js_heap_used_bytes
    ):
        return MemoryClassificationEvidence(
            category=MemoryClassification.INTENTIONAL_HISTORY,
            evidence="JS heap and visible message history grew together before reset/reload",
            sample_labels=(baseline.label, peak.label),
        )
    return MemoryClassificationEvidence(
        category=MemoryClassification.TEMPORARY_LOAD,
        evidence="no retained-reference or history correlation was observed",
        sample_labels=(baseline.label, peak.label),
    )


def _classify_process_memory(samples: tuple[MemorySample, ...]) -> MemoryClassificationEvidence | None:
    baseline = _sample_by_label(samples, "baseline")
    peak = max(samples, key=lambda item: sum(item.process_memory_bytes.values()), default=None)
    if baseline is None or peak is None or not baseline.process_memory_bytes or not peak.process_memory_bytes:
        return None
    heap_values = tuple(sample.js_heap_used_bytes for sample in samples if sample.js_heap_used_bytes is not None)
    if not heap_values or baseline.js_heap_used_bytes is None:
        return None
    js_heap_delta = max(value - baseline.js_heap_used_bytes for value in heap_values)
    process_delta = sum(peak.process_memory_bytes.values()) - sum(baseline.process_memory_bytes.values())
    if process_delta > max(_MIN_RETAINED_BYTES, js_heap_delta * 2):
        return MemoryClassificationEvidence(
            category=MemoryClassification.EXTERNAL_PROCESS,
            evidence=f"process memory grew {process_delta} bytes beyond the JS heap signal",
            sample_labels=(baseline.label, peak.label),
        )
    return None


def classify_samples(samples: tuple[MemorySample, ...]) -> tuple[MemoryClassificationEvidence, ...]:
    """Classify observed signals without deriving an expected value from app code."""

    heap_classification = _classify_heap_and_dom(samples)
    process_classification = _classify_process_memory(samples)
    return (
        (heap_classification, process_classification) if process_classification is not None else (heap_classification,)
    )
