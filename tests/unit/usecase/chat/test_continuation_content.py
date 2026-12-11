"""Tests for assistant continuation content helpers."""

from __future__ import annotations

from filomesa.domain.services.provider_content import split_provider_content_parts
from filomesa.usecase.chat.continuation_content import (
    merge_continuation_prefix,
    merge_continuation_prefix_parts,
)


def test_merge_continuation_prefix_folds_full_prefix_repeat() -> None:
    assert merge_continuation_prefix("Info is", "Info is meaningful") == "Info is meaningful"


def test_merge_continuation_prefix_folds_partial_overlap() -> None:
    assert merge_continuation_prefix("abc", "bcdef") == "abcdef"
    assert merge_continuation_prefix("abc", "bc") == "abc"


def test_merge_continuation_prefix_handles_completed_match_before_more_prefix_text() -> None:
    assert merge_continuation_prefix("abca", "abc") == "abcabc"


def test_merge_continuation_prefix_preserves_suffix_only_delta() -> None:
    assert merge_continuation_prefix("Edited prefix", " suffix") == "Edited prefix suffix"


def test_merge_continuation_prefix_extracts_think_reasoning_before_overlap() -> None:
    assert merge_continuation_prefix_parts("Good even", "<think></think>Good evening.").content == "Good evening."
    assert merge_continuation_prefix_parts("Good even", "<think></think>Good evening.").reasoning == ""
    assert merge_continuation_prefix_parts("that i", "<think>plan</think>that i am ").content == "that i am "
    assert merge_continuation_prefix_parts("that i", "<think>plan</think>that i am ").reasoning == "plan"
    merged = merge_continuation_prefix_parts("that i", "<think>a</think><think>b</think>that i am ")
    assert merged.content == "that i am "
    assert merged.reasoning == "ab"


def test_split_provider_content_parts_extracts_think_reasoning_without_continuation() -> None:
    parts = split_provider_content_parts("<think>plan</think>Hello")
    assert parts.answer == "Hello"
    assert parts.reasoning == "plan"


def test_merge_continuation_prefix_treats_malformed_think_as_answer_content() -> None:
    assert merge_continuation_prefix("that i", "<think>that i am ") == "that i<think>that i am "


def test_merge_continuation_prefix_handles_empty_sides() -> None:
    assert merge_continuation_prefix("", "generated") == "generated"
    assert merge_continuation_prefix("Prefix", "") == "Prefix"


def test_merge_continuation_prefix_handles_long_repeated_prefix_quickly() -> None:
    prefix = ("0123456789" * 4_000) + "boundary"
    provider_content = "boundary and suffix"
    assert merge_continuation_prefix(prefix, provider_content) == f"{prefix} and suffix"
