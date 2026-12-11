"""Adapter mapping of provider reasoning/content envelopes to the canonical shape."""

from __future__ import annotations

import pytest
from openai import BaseModel as OpenAIModel
from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import ChoiceDelta
from pydantic import ConfigDict

from filomesa.infrastructure.providers.reasoning_envelope import normalize_reasoning_envelope
from tests.unit.infrastructure.providers.reasoning_envelope_fixtures import (
    CANONICAL_CASES,
    ENVELOPE_CASES,
    EnvelopeCase,
)


def _delta(raw_delta: dict[str, object]) -> ChoiceDelta:
    chunk = construct_type(value={"choices": [{"index": 0, "delta": raw_delta}]}, type_=ChatCompletionChunk)
    assert isinstance(chunk, ChatCompletionChunk)
    return chunk.choices[0].delta


@pytest.mark.parametrize("case", [*ENVELOPE_CASES, *CANONICAL_CASES], ids=lambda case: case.name)
def test_normalize_reasoning_envelope_yields_canonical_delta(case: EnvelopeCase) -> None:
    delta = _delta(case.raw_delta)

    normalize_reasoning_envelope(delta)

    assert delta.content == case.content
    assert getattr(delta, "reasoning_content", None) == case.reasoning_content
    assert "reasoning" not in (delta.model_extra or {})


def test_normalize_reasoning_envelope_keeps_reasoning_details() -> None:
    delta = _delta({"reasoning": "plan", "reasoning_details": [{"type": "reasoning.text", "text": "plan"}]})

    normalize_reasoning_envelope(delta)

    assert (delta.model_extra or {})["reasoning_details"] == [{"type": "reasoning.text", "text": "plan"}]


def test_normalize_reasoning_envelope_serializes_without_warnings_for_list_content(
    recwarn: pytest.WarningsRecorder,
) -> None:
    delta = _delta({"content": [{"type": "text", "text": "x"}]})

    normalize_reasoning_envelope(delta)

    assert delta.model_dump(exclude_none=True) == {"content": "x"}
    assert len(recwarn) == 0


def test_normalize_reasoning_envelope_handles_string_and_unsupported_list_items(
    caplog: pytest.LogCaptureFixture,
) -> None:
    delta = _delta({"content": ["answer", object()]})

    normalize_reasoning_envelope(delta)

    assert delta.content == "answer"
    assert "Ignoring unsupported content chunk: object" in caplog.text


def test_normalize_reasoning_envelope_accepts_model_without_extra_fields() -> None:
    class ContentOnlyModel(OpenAIModel):
        model_config = ConfigDict(extra="ignore")

        content: list[object] | None = None
        refusal: str | None = None

    message = ContentOnlyModel(content=[{"type": "text", "text": "answer"}])
    assert message.model_extra is None

    normalize_reasoning_envelope(message)

    assert message.content == "answer"
