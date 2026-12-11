"""Stored Decision part contracts: emptiness, discriminator pinning, and choice option uniqueness."""

from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.decision_question import DecisionChoiceQuestion

_INPUT: dict[str, Any] = {
    "type": "decision_input",
    "model": "llama/decider",
    "state": "",
    "questions": {"q": {"type": "noul", "instructions": "Is it?"}},
}
_OUTPUT: dict[str, Any] = {
    "type": "decision_output",
    "model": "llama/decider",
    "answers": {"q": {"type": "noul", "noul": 0.5}},
    "usage": {"input_tokens": 1, "output_tokens": 0},
}


@pytest.mark.parametrize("payload", [_INPUT, _OUTPUT])
def test_decision_parts_are_never_empty(payload: dict[str, Any]) -> None:
    assert parse_content_part(payload).is_empty() is False


def _choice(options: list[dict[str, str]], type_: str = "choice") -> dict[str, Any]:
    return {"type": type_, "instructions": "Kind?", "options": options}


def test_choice_question_rejects_duplicate_option_names() -> None:
    with pytest.raises(ValidationError, match="unique"):
        DecisionChoiceQuestion.model_validate(_choice([{"name": "a"}, {"name": "a"}]))


def test_choice_question_accepts_distinct_option_names() -> None:
    parsed = DecisionChoiceQuestion.model_validate(_choice([{"name": "a"}, {"name": "b"}]))
    assert [option.name for option in parsed.options] == ["a", "b"]


def test_choice_question_pins_its_type_discriminator() -> None:
    with pytest.raises(AppException, match="type must be choice"):
        DecisionChoiceQuestion.model_validate(_choice([{"name": "a"}, {"name": "b"}], type_="noul"))
