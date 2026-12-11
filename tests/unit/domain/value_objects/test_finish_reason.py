"""Closed finish reason vocabulary and its input normalization."""

import pytest

from filomesa.domain.value_objects.generation_record import FinishReason, normalize_finish_reason
from filomesa.domain.value_objects.workflow_when_fields import (
    STREAM_CHUNK_FIELD_SPECS,
    STREAM_FINISHED_FIELD_SPECS,
    WhenFieldSpecModel,
)

EXPECTED_VALUES = ("stop", "length", "content_filter", "tool_calls", "function_call", "aborted", "other")


def test_vocabulary_is_closed_to_the_documented_values() -> None:
    assert tuple(item.value for item in FinishReason) == EXPECTED_VALUES


@pytest.mark.parametrize("value", EXPECTED_VALUES)
def test_known_values_are_preserved(value: str) -> None:
    assert normalize_finish_reason(value) == value


@pytest.mark.parametrize("value", ["end_turn", "STOP", "max_tokens", "unknown"])
def test_values_outside_vocabulary_become_other(value: str) -> None:
    assert normalize_finish_reason(value) is FinishReason.OTHER


@pytest.mark.parametrize("value", [None, ""])
def test_empty_input_stays_none(value: str | None) -> None:
    assert normalize_finish_reason(value) is None


@pytest.mark.parametrize("specs", [STREAM_CHUNK_FIELD_SPECS, STREAM_FINISHED_FIELD_SPECS])
def test_when_spec_exposes_the_closed_vocabulary(specs: tuple[WhenFieldSpecModel, ...]) -> None:
    (spec,) = [s for s in specs if s.path == "event.stream.finish_reason"]
    assert spec.enum_values == EXPECTED_VALUES
