"""Provider-neutral delta text normalization."""

from __future__ import annotations

import pytest

from filomesa.domain.services.provider_content import (
    NormalizedDeltaText,
    ProviderContentParts,
    ProviderContentStreamNormalizer,
    normalize_delta_text,
    split_provider_content_parts,
)


@pytest.mark.parametrize(
    ("answer_parts", "reasoning_parts", "candidates", "expected"),
    [
        ([], [], [], NormalizedDeltaText(content=None, reasoning=None)),
        ([""], [], [None, None], NormalizedDeltaText(content="", reasoning=None)),
        (["a", "b"], [], [], NormalizedDeltaText(content="ab", reasoning=None)),
        ([], ["x", "y"], [None], NormalizedDeltaText(content=None, reasoning="xy")),
        ([], [], ["", "second"], NormalizedDeltaText(content=None, reasoning="second")),
        ([], [], ["first", "second"], NormalizedDeltaText(content=None, reasoning="first")),
        ([], ["parts"], ["candidate"], NormalizedDeltaText(content=None, reasoning="candidate")),
        ([], ["parts"], [None, ""], NormalizedDeltaText(content=None, reasoning="parts")),
    ],
)
def test_normalize_delta_text(
    answer_parts: list[str],
    reasoning_parts: list[str],
    candidates: list[str | None],
    expected: NormalizedDeltaText,
) -> None:
    result = normalize_delta_text(
        answer_parts=answer_parts, reasoning_parts=reasoning_parts, reasoning_candidates=candidates
    )

    assert result == expected


def test_stream_normalizer_splits_a_leading_tag_across_chunk_boundaries() -> None:
    normalizer = ProviderContentStreamNormalizer()

    assert normalizer.feed("<th").answer == ""
    assert normalizer.pending_content == "<th"
    assert normalizer.feed("ink>plan").answer == ""
    assert normalizer.pending_content == "<think>plan"
    assert normalizer.feed("ning</think>Answer") == ProviderContentParts(answer="Answer", reasoning="planning")
    assert normalizer.pending_content == ""


def test_stream_normalizer_supports_thought_blocks_and_empty_reasoning() -> None:
    normalizer = ProviderContentStreamNormalizer()

    assert normalizer.feed("<thought></thought><think>next</think>Body") == ProviderContentParts(
        answer="Body", reasoning="next"
    )


def test_stream_normalizer_only_recognizes_tags_at_the_start() -> None:
    normalizer = ProviderContentStreamNormalizer()

    assert normalizer.feed("A <think>literal</think>") == ProviderContentParts(
        answer="A <think>literal</think>", reasoning=""
    )


def test_stream_normalizer_releases_a_non_tag_opening_candidate_as_content() -> None:
    normalizer = ProviderContentStreamNormalizer()

    assert normalizer.feed("<thx>") == ProviderContentParts(answer="<thx>", reasoning="")
    assert normalizer.pending_content == ""


def test_stream_normalizer_flushes_unclosed_blocks_as_original_content() -> None:
    normalizer = ProviderContentStreamNormalizer()
    assert normalizer.feed("<thought>unfinished") == ProviderContentParts(answer="", reasoning="")

    assert normalizer.finish().answer == "<thought>unfinished"


def test_non_stream_normalizer_shares_thought_tag_vocabulary_and_keeps_unclosed_input() -> None:
    assert split_provider_content_parts("<thought>considered</thought>Answer").model_dump() == {
        "answer": "Answer",
        "reasoning": "considered",
    }
    assert split_provider_content_parts("<think>unfinished").answer == "<think>unfinished"


def test_normalize_delta_text_uses_refusal_when_answer_is_empty() -> None:
    result = normalize_delta_text(
        answer_parts=[], reasoning_parts=[], reasoning_candidates=[], refusal="I cannot help with that request."
    )

    assert result == NormalizedDeltaText(content="I cannot help with that request.", reasoning=None)


@pytest.mark.parametrize(
    ("answer_parts", "refusal", "expected"),
    [
        (["answer"], "refusal", "answer"),
        ([""], "refusal", "refusal"),
        ([], "", None),
    ],
)
def test_normalize_delta_text_refusal_fallback_conditions(
    answer_parts: list[str], refusal: str, expected: str | None
) -> None:
    result = normalize_delta_text(
        answer_parts=answer_parts, reasoning_parts=[], reasoning_candidates=[], refusal=refusal
    )

    assert result.content == expected
