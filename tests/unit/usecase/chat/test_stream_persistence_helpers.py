"""Tests for assistant stream persistence helpers."""

from __future__ import annotations

from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.usecase.chat.stream_persistence import aborted_generation_result


def test_aborted_generation_result_creates_result_when_metadata_is_missing() -> None:
    assert aborted_generation_result(None).finish_reason == "aborted"


def test_aborted_generation_result_preserves_existing_metadata() -> None:
    result = GenerationResult(finish_reason=FinishReason.STOP)

    aborted = aborted_generation_result(result)

    assert aborted.finish_reason == "aborted"
    assert result.finish_reason == "stop"
