"""Tests for provider chat-completion content normalization."""

from __future__ import annotations

import pytest
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.chat.chat_completion import Choice

from filomesa.infrastructure.providers.chat_completion_normalizer import normalize_chat_completion


def _completion(content: str | None, refusal: str | None = None) -> ChatCompletion:
    return ChatCompletion(
        id="chatcmpl-test",
        object="chat.completion",
        created=0,
        model="test-model",
        choices=[
            Choice(
                index=0,
                finish_reason="stop",
                message=ChatCompletionMessage(role="assistant", content=content, refusal=refusal),
            )
        ],
    )


def test_normalize_chat_completion_keeps_plain_answer_unchanged() -> None:
    completion = _completion("plain answer")

    result = normalize_chat_completion(completion)

    assert result is completion
    assert result.choices[0] is completion.choices[0]


def test_normalize_chat_completion_keeps_non_string_content_unchanged() -> None:
    completion = _completion(None)

    result = normalize_chat_completion(completion)

    assert result is completion
    assert result.choices[0] is completion.choices[0]


def test_normalize_chat_completion_uses_refusal_as_content_and_preserves_refusal() -> None:
    # Shape documented by https://platform.openai.com/docs/api-reference/chat/object
    completion = _completion(None, refusal="I cannot help with that request.")

    result = normalize_chat_completion(completion)

    message = result.choices[0].message
    assert message.content == "I cannot help with that request."
    assert message.refusal == "I cannot help with that request."


def test_normalize_chat_completion_keeps_content_when_refusal_is_also_present(caplog: pytest.LogCaptureFixture) -> None:
    completion = _completion("answer", refusal="refusal")

    result = normalize_chat_completion(completion)

    message = result.choices[0].message
    assert message.content == "answer"
    assert message.refusal == "refusal"
    assert "Provider returned both content and refusal" in caplog.text


def test_normalize_chat_completion_keeps_empty_content_when_refusal_is_empty() -> None:
    completion = _completion(None, refusal="")

    result = normalize_chat_completion(completion)

    assert result.choices[0].message.content is None


def test_normalize_chat_completion_maps_reasoning_alias_and_think_tags() -> None:
    completion = ChatCompletion.model_validate(
        {
            "id": "c",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "<think>inline</think>answer", "reasoning": "side"},
                }
            ],
        }
    )

    result = normalize_chat_completion(completion)

    message = result.choices[0].message
    assert message.content == "answer"
    assert getattr(message, "reasoning_content", None) == "sideinline"
    assert "reasoning" not in (message.model_extra or {})


def test_normalize_chat_completion_flattens_mistral_content_list() -> None:
    completion = ChatCompletion.construct(
        id="c",
        object="chat.completion",
        created=0,
        model="m",
        choices=[
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": [{"type": "text", "text": "ponder"}]},
                        {"type": "text", "text": "done"},
                    ],
                },
            }
        ],
    )

    result = normalize_chat_completion(completion)

    message = result.choices[0].message
    assert message.content == "done"
    assert getattr(message, "reasoning_content", None) == "ponder"
