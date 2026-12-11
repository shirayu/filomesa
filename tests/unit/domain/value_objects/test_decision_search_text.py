"""Decision search text holds only user-authored words, checked against independently authored literals."""

import json
from pathlib import Path
from typing import Any

import pytest

from filomesa.domain.value_objects.content_part_operations import extract_search_text, parse_content_part

_EXAMPLES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "decision_summary" / "examples.json").read_text("utf-8")
)


# Independently authored: only user-authored words and chosen option names, never the fixed summary phrases.
_SEARCH_TEXT = {
    "choice with string state": (
        "The package arrived damaged. What is the main problem? damage Item is broken delay",
        "damage",
    ),
    "score with JSON state": ('{"a":[1,true],"b":2} How good is it? poor fair good', ""),
    "noul with partial criteria and a second noul without": (
        "Customer asks for money back. Should we refund? Refund is due Is the customer angry?",
        "",
    ),
}


@pytest.mark.parametrize("example", _EXAMPLES, ids=[example["name"] for example in _EXAMPLES])
def test_search_text_holds_only_the_words_of_the_decision(example: dict[str, Any]) -> None:
    expected_input, expected_output = _SEARCH_TEXT[example["name"]]

    assert extract_search_text([parse_content_part(example["input"])]) == expected_input
    assert extract_search_text([parse_content_part(example["output"])]) == expected_output
    for fixed_phrase in ("uncalibrated", "reasoning", "Probabilities"):
        assert fixed_phrase not in expected_input + expected_output
