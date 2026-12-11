"""Tests for streaming reasoning content extraction utilities."""

from __future__ import annotations

from unittest.mock import MagicMock

from filomesa.infrastructure.providers.streaming_reasoning_timing import extract_content_and_reasoning_delta


def test_extract_content_and_reasoning_delta_returns_none_when_choices_are_empty() -> None:
    chunk = MagicMock()
    chunk.choices = []

    content_delta, reasoning_delta = extract_content_and_reasoning_delta(chunk)

    assert content_delta is None
    assert reasoning_delta is None


def test_extract_content_and_reasoning_delta_returns_reasoning_when_attribute_is_string() -> None:
    delta = MagicMock()
    delta.content = "reply"
    delta.reasoning_content = "thinking text"

    choice = MagicMock()
    choice.delta = delta

    chunk = MagicMock()
    chunk.choices = [choice]

    content_delta, reasoning_delta = extract_content_and_reasoning_delta(chunk)

    assert content_delta == "reply"
    assert reasoning_delta == "thinking text"


def test_extract_content_and_reasoning_delta_uses_model_dump_when_attribute_not_string() -> None:
    delta = MagicMock()
    delta.content = "reply"
    delta.reasoning_content = {"unexpected": "shape"}
    delta.model_dump.return_value = {"content": "reply", "reasoning_content": "from dump"}

    choice = MagicMock()
    choice.delta = delta

    chunk = MagicMock()
    chunk.choices = [choice]

    content_delta, reasoning_delta = extract_content_and_reasoning_delta(chunk)

    assert content_delta == "reply"
    assert reasoning_delta == "from dump"


def test_extract_content_and_reasoning_delta_falls_back_when_model_dump_fails() -> None:
    delta = MagicMock()
    delta.content = "assistant reply"
    delta.reasoning_content = {"unexpected": "shape"}
    delta.model_dump.side_effect = RuntimeError("serialize failed")

    choice = MagicMock()
    choice.delta = delta

    chunk = MagicMock()
    chunk.choices = [choice]

    content_delta, reasoning_delta = extract_content_and_reasoning_delta(chunk)

    assert content_delta == "assistant reply"
    assert reasoning_delta is None
