"""Totals over a fixed set of saved messages, checked against hand-computed values."""

from datetime import datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_session_statistics import ChatSessionStatistics
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import (
    FinishReason,
    GenerationFailure,
    GenerationFailureSource,
    GenerationResult,
    GenerationTelemetry,
    TokenUsage,
)
from filomesa.domain.value_objects.message_role import MessageRole


def _message(
    role: MessageRole,
    result: GenerationResult | None = None,
    telemetry: GenerationTelemetry | None = None,
) -> ChatMessage:
    return ChatMessage(
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text="x")],
        generation_result=result,
        generation_telemetry=telemetry,
    )


def _timed(start: str, end: str | None, first_token_ms: int | None = None) -> GenerationTelemetry:
    return GenerationTelemetry(
        started_at=datetime.fromisoformat(start),
        completed_at=datetime.fromisoformat(end) if end else None,
        time_to_first_token_ms=first_token_ms,
    )


def test_totals_cover_completed_aborted_failed_and_unrecorded_generations() -> None:
    completed = _message(
        MessageRole.ASSISTANT,
        GenerationResult(
            finish_reason=FinishReason.STOP,
            token_usage=TokenUsage(prompt_tokens=7, completion_tokens=3, total_tokens=10),
        ),
        _timed("2026-12-24T00:00:00+00:00", "2026-12-24T00:00:02+00:00", 100),
    )
    aborted_without_completion = _message(
        MessageRole.ASSISTANT,
        GenerationResult(finish_reason=FinishReason.ABORTED),
        _timed("2026-12-24T00:00:00+00:00", None, 301),
    )
    # A failure wins over an abort, and a prompt count without a total still counts toward the prompt sum.
    failed = _message(
        MessageRole.ASSISTANT,
        GenerationResult(
            finish_reason=FinishReason.ABORTED,
            token_usage=TokenUsage(prompt_tokens=5),
            failure=GenerationFailure(source=GenerationFailureSource.CLIENT_REPORTED),
        ),
        _timed("2026-12-24T09:00:00+09:00", "2026-12-24T00:00:00.500000"),
    )
    messages = [
        _message(MessageRole.SYSTEM),
        _message(MessageRole.USER),
        completed,
        aborted_without_completion,
        failed,
        _message(MessageRole.ASSISTANT),
    ]

    statistics = ChatSessionStatistics.from_messages(messages)

    assert statistics.model_dump() == {
        "generation_count": 3,
        "failed_count": 1,
        "aborted_count": 1,
        "prompt_tokens": 12,
        "completion_tokens": 3,
        "total_tokens": 10,
        "missing_total_tokens_count": 2,
        "total_duration_ms": 2500,
        "average_time_to_first_token_ms": 200,
    }


def test_unrecorded_values_are_absent_rather_than_zero() -> None:
    reversed_clock = _message(
        MessageRole.ASSISTANT,
        GenerationResult(finish_reason=FinishReason.STOP),
        _timed("2026-12-24T00:00:05+00:00", "2026-12-24T00:00:00+00:00"),
    )

    statistics = ChatSessionStatistics.from_messages([reversed_clock])

    assert statistics.generation_count == 1
    assert statistics.missing_total_tokens_count == 1
    assert statistics.prompt_tokens is None
    assert statistics.completion_tokens is None
    assert statistics.total_tokens is None
    assert statistics.total_duration_ms is None
    assert statistics.average_time_to_first_token_ms is None
