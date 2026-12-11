"""System One question contract boundaries."""

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.value_objects.system_one import (
    SystemOneChoiceQuestion,
    SystemOneNoulQuestion,
    SystemOneQuestion,
    SystemOneScoreQuestion,
)

_QUESTION: TypeAdapter[SystemOneQuestion] = TypeAdapter(SystemOneQuestion)


def _score(levels: int) -> dict[str, Any]:
    return {"type": "score", "instructions": "How urgent?", "criteria": [f"level {i}" for i in range(levels)]}


@pytest.mark.parametrize("levels", [2, 10])
def test_score_accepts_two_to_ten_levels(levels: int) -> None:
    parsed = _QUESTION.validate_python(_score(levels))
    assert isinstance(parsed, SystemOneScoreQuestion)
    assert len(parsed.criteria) == levels


@pytest.mark.parametrize("levels", [0, 1, 11])
def test_score_rejects_out_of_range_levels(levels: int) -> None:
    with pytest.raises(ValidationError):
        _QUESTION.validate_python(_score(levels))


def test_choice_requires_at_least_two_options_and_keeps_null_descriptions() -> None:
    parsed = _QUESTION.validate_python(
        {"type": "choice", "instructions": "Route?", "criteria": {"billing": None, "shipping": "Parcels"}}
    )
    assert isinstance(parsed, SystemOneChoiceQuestion)
    assert parsed.criteria == {"billing": None, "shipping": "Parcels"}
    with pytest.raises(ValidationError):
        _QUESTION.validate_python({"type": "choice", "instructions": "Route?", "criteria": {"only": None}})


def test_noul_criteria_is_optional_and_closed() -> None:
    parsed = _QUESTION.validate_python({"type": "noul", "instructions": "Angry?"})
    assert isinstance(parsed, SystemOneNoulQuestion)
    assert parsed.criteria is None
    with pytest.raises(ValidationError):
        _QUESTION.validate_python({"type": "noul", "instructions": "Angry?", "criteria": {"maybe": "x"}})


def test_unknown_type_and_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _QUESTION.validate_python({"type": "rank", "instructions": "x", "criteria": []})
    with pytest.raises(ValidationError):
        _QUESTION.validate_python({"type": "noul", "instructions": "x", "extra": 1})
