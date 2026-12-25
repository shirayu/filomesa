"""Read-time statistics over the generations a chat session currently holds."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult, GenerationTelemetry
from filomesa.domain.value_objects.identifiers import DurationMilliseconds, TokenCount


class ChatSessionStatistics(BaseModel):
    """Totals over every branch of one session, counted from the messages that still exist.

    A generation is an assistant message that records a generation result, so deleting an answer removes it from
    every total. A delete-source replay snapshot is not a generation of its own. A sum or average is ``None``
    when no counted generation recorded the value, which is different from a recorded zero.
    """

    model_config = ConfigDict(frozen=True)

    generation_count: int = Field(ge=0)
    failed_count: int = Field(ge=0, description="Generations that record a failure, whoever observed it.")
    aborted_count: int = Field(ge=0, description="Generations stopped before completion without a failure.")
    prompt_tokens: TokenCount | None
    completion_tokens: TokenCount | None
    total_tokens: TokenCount | None
    missing_total_tokens_count: int = Field(ge=0, description="Generations absent from `total_tokens`.")
    total_duration_ms: DurationMilliseconds | None = Field(
        description="Sum over the generations that record both a start and a later completion."
    )
    average_time_to_first_token_ms: DurationMilliseconds | None

    @classmethod
    def from_messages(cls, messages: Iterable[ChatMessage]) -> Self:
        generations = [
            (message.generation_result, message.generation_telemetry)
            for message in messages
            if message.is_assistant_message() and message.generation_result is not None
        ]
        results = [result for result, _ in generations]
        usages = [result.token_usage for result in results if result.token_usage is not None]
        total_tokens = [usage.total_tokens for usage in usages if usage.total_tokens is not None]
        durations = [duration for _, telemetry in generations if (duration := _duration_ms(telemetry)) is not None]
        first_token_times = [
            telemetry.time_to_first_token_ms
            for _, telemetry in generations
            if telemetry is not None and telemetry.time_to_first_token_ms is not None
        ]
        return cls(
            generation_count=len(results),
            failed_count=sum(result.failure is not None for result in results),
            aborted_count=sum(_is_aborted(result) for result in results),
            prompt_tokens=_sum_recorded(usage.prompt_tokens for usage in usages),
            completion_tokens=_sum_recorded(usage.completion_tokens for usage in usages),
            total_tokens=_sum_recorded(total_tokens),
            missing_total_tokens_count=len(results) - len(total_tokens),
            total_duration_ms=_sum_recorded(durations),
            average_time_to_first_token_ms=(
                round(sum(first_token_times) / len(first_token_times)) if first_token_times else None
            ),
        )


def _is_aborted(result: GenerationResult) -> bool:
    return result.failure is None and result.finish_reason == FinishReason.ABORTED


def _sum_recorded(values: Iterable[int | None]) -> int | None:
    recorded = [value for value in values if value is not None]
    return sum(recorded) if recorded else None


def _duration_ms(telemetry: GenerationTelemetry | None) -> int | None:
    if telemetry is None or telemetry.started_at is None or telemetry.completed_at is None:
        return None
    elapsed = _as_utc(telemetry.completed_at) - _as_utc(telemetry.started_at)
    milliseconds = round(elapsed.total_seconds() * 1000)
    # Imported documents supply their own timestamps, so an end before the start is possible.
    return milliseconds if milliseconds >= 0 else None


def _as_utc(value: datetime) -> datetime:
    """Read an offset-less timestamp from an imported document as UTC so it stays comparable."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
