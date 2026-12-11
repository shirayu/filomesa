"""Fixed provider delta shapes and their expected canonical form.

The expectations are owned by this file, not derived from the implementation. Shapes follow the
public documentation of each provider; the source is noted per case.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class EnvelopeCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    """One raw upstream delta and the canonical (content, reasoning_content) it must become."""

    name: str
    raw_delta: dict[str, Any]
    content: str | None
    reasoning_content: str | None


ENVELOPE_CASES: list[EnvelopeCase] = [
    # https://docs.vllm.ai/en/latest/features/reasoning_outputs.html (verified: delta.reasoning)
    EnvelopeCase(
        name="vllm_reasoning",
        raw_delta={"role": "assistant", "reasoning": "step one"},
        content=None,
        reasoning_content="step one",
    ),
    # https://github.com/ollama/ollama/blob/main/openai/openai.go (verified in source: Delta and Message
    # carry `reasoning` set from the native `thinking`; the docs pages do not state this)
    EnvelopeCase(
        name="ollama_reasoning_with_empty_content",
        raw_delta={"content": "", "reasoning": "hmm"},
        content="",
        reasoning_content="hmm",
    ),
    # https://console.groq.com/docs/reasoning (verified for message.reasoning; delta shape is the
    # streaming analogue and is not shown on the page)
    EnvelopeCase(
        name="groq_reasoning",
        raw_delta={"content": "answer", "reasoning": "why"},
        content="answer",
        reasoning_content="why",
    ),
    # https://openrouter.ai/docs/use-cases/reasoning-tokens (verified: reasoning, delta.reasoning_details)
    EnvelopeCase(
        name="openrouter_reasoning_with_details",
        raw_delta={
            "content": "",
            "reasoning": "plan",
            "reasoning_details": [{"type": "reasoning.text", "text": "plan"}],
        },
        content="",
        reasoning_content="plan",
    ),
    # LiteLLM-style duplication: the same text under both names must not be doubled.
    EnvelopeCase(
        name="both_names_same_text",
        raw_delta={"reasoning_content": "dup", "reasoning": "dup"},
        content=None,
        reasoning_content="dup",
    ),
    # reasoning_content wins when it is non-empty; the other name is dropped, never concatenated.
    EnvelopeCase(
        name="both_names_differ",
        raw_delta={"reasoning_content": "first", "reasoning": "second"},
        content=None,
        reasoning_content="first",
    ),
    # An empty reasoning_content falls through to the other name.
    EnvelopeCase(
        name="empty_reasoning_content_falls_back",
        raw_delta={"reasoning_content": "", "reasoning": "fallback"},
        content=None,
        reasoning_content="fallback",
    ),
    # https://docs.mistral.ai/capabilities/reasoning/ (verified: thinking/text chunk list)
    EnvelopeCase(
        name="mistral_thinking_and_text",
        raw_delta={
            "content": [
                {
                    "type": "thinking",
                    "thinking": [{"type": "text", "text": "ponder "}, {"type": "text", "text": "more"}],
                },
                {"type": "text", "text": "Hi, "},
                {"type": "text", "text": "there"},
            ]
        },
        content="Hi, there",
        reasoning_content="ponder more",
    ),
    EnvelopeCase(
        name="mistral_text_only",
        raw_delta={"content": [{"type": "text", "text": "plain"}]},
        content="plain",
        reasoning_content=None,
    ),
    EnvelopeCase(
        name="mistral_unknown_chunk_type_ignored",
        raw_delta={"content": [{"type": "reference", "reference_ids": [1]}, {"type": "text", "text": "kept"}]},
        content="kept",
        reasoning_content=None,
    ),
    EnvelopeCase(name="mistral_empty_list", raw_delta={"content": []}, content=None, reasoning_content=None),
]

# Shapes that already are canonical and must pass through unchanged.
CANONICAL_CASES: list[EnvelopeCase] = [
    # https://api-docs.deepseek.com/guides/reasoning_model (official page could not be fetched; indirect
    # evidence only: LiteLLM's DeepSeek transformation quotes the API error naming `reasoning_content`)
    EnvelopeCase(
        name="deepseek_reasoning_content",
        raw_delta={"reasoning_content": "think", "content": None},
        content=None,
        reasoning_content="think",
    ),
    # https://github.com/ggml-org/llama.cpp/tree/master/tools/server
    EnvelopeCase(
        name="llama_cpp_reasoning_content",
        raw_delta={"reasoning_content": "t", "content": "a"},
        content="a",
        reasoning_content="t",
    ),
    EnvelopeCase(
        name="openai_plain", raw_delta={"role": "assistant", "content": "hi"}, content="hi", reasoning_content=None
    ),
]
